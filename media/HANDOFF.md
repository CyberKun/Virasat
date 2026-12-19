# Section B: media pipeline handoff

`media/pipeline.py` provides `extract(path, workdir) -> dict`. It turns an uploaded cooking video into the `contracts/observations.json` shape: duration, timestamped speech segments and up to 24 selected JPEG frames. Everything runs locally on the CPU. Nothing in `media/` calls a cloud service, downloads a model on its own or sends media anywhere.

## Files

| File | Purpose |
|---|---|
| `pipeline.py` | `extract()`: input validation, one-pass decode, silence check, transcription call, segment normalisation, frame output |
| `selection.py` | Pure NumPy frame selection (no I/O), unit-testable |
| `transcribe.py` | faster-whisper adapter. Loaded lazily from local files only and cached per process |
| `setup_model.py` | Manual, opt-in model download (`--yes` required) |
| `bench.py` | Local benchmark on a generated clip |
| `tests/test_pipeline.py` | Simulated tests: generated media and injected transcript stubs, no model |
| `tests/test_real_model.py` | Real-model tests, opt-in through `VIRASAT_REAL_MODEL_TEST=1` |
| `tests/synth.py` | Generates synthetic video and audio with PyAV |
| `requirements.txt`, `.gitignore` | Pinned dependencies. `models/`, `.tmp/`, `.venv/` and `.uv-cache/` are ignored |

## Interface

```python
extract(path: Path, workdir: Path, *, transcriber=None, config=None) -> dict
# {"duration": 35.0,
#  "segments": [{"start": 3.0, "end": 6.0, "text": "..."}],
#  "frames":   [{"at": 22.0, "path": "frame-022000.jpg"}]}
```

- The returned keys are exactly the contract's keys; nothing extra is added. Times are seconds, rounded to 0.01. Segment `start` is rounded down and `end` rounded up, so a citation made at the true start stays inside the segment.
- `frames[].path` is a bare file name directly inside `workdir`, and the file is a JPEG whose long side is at most 768 px. `frames[].at` is the timestamp of the decoded frame that was saved, so Section C must cite it exactly as given.
- Segment text is the model output with only the surrounding whitespace removed. Script (Devanagari or Latin) is not changed and nothing is transliterated or translated (`task="transcribe"`).
- `transcriber` and `config` are optional keyword-only arguments that tests use for injection. `core.analyze` calls the two-argument form.
- Errors:
  - `ValueError` means the input was rejected: not MP4/MOV/WebM, no video stream, an unsupported codec, a size outside 16 to 4096 px, longer than 300 s, too many frames, undecodable data, or a `workdir` that does not exist.
  - `RuntimeError` means a dependency is missing, the model is missing or fails to load, transcription fails, or the transcriber returns malformed segments.
  - The server maps `ValueError` to 422 and `RuntimeError` to 503.
- The temporary folder `workdir/.media-<uuid>/` is always removed. On error, no frame files are left behind.

## Architecture

```
input.video ─► sniff magic bytes ─► av.open(format=mov|matroska, protocol_whitelist=file)
              │ validate streams, codecs, dimensions, reported duration
              ▼
         one demux pass ──► audio frames ─► resample 16 kHz mono float32 (timeline-aligned)
              │
              └─► video frames ─► every `interval` s: 768px JPEG candidate (disk)
                                   + 128px analysis image (sharpness, brightness)
                                   + 48px colour thumbnail (motion, change, duplicates)
              ▼
     digital silence?  yes ─► segments = []        (model never loaded)
              │ no
              ▼
     transcriber(audio) ─► normalize_segments (validate, clamp, split long segments)
              ▼
     selection.select(...) ─► ≤ 24 picks ─► move picked JPEGs into workdir, delete the rest
```

- **No full video in memory.** For each analysis sample the pipeline keeps about 7 KB of thumbnail plus a JPEG on disk. Audio for 300 s is at most about 19 MB.
- **Security.** The upload has no trustworthy extension, so the demuxer is chosen from the magic bytes. Only the MP4/MOV and Matroska/WebM demuxers are allowed, which stops FFmpeg from probing playlists or other formats that reference other files or URLs. There are also codec allowlists, size, duration and frame-count limits, and a check that output paths stay inside `workdir`.
- **Timeline.** Time zero is the earliest stream start. Audio is placed by its timestamps: a late-starting audio stream is padded with zeros, and gaps over 100 ms are filled with silence. Speech timestamps therefore share the video clock.
- **Orientation.** The display-matrix rotation of phone clips is applied to the frames.

## Frame selection algorithm and trade-offs

**Sampling.** The analysis interval is `max(0.5 s, duration / 360)`. That gives 0.5 s for clips up to 180 s and 0.83 s at 300 s, so a clip has at most about 360 candidates. Every frame is still decoded, because codecs require it, but only sampled frames are converted.

**Change metric.** The difference between two images is the mean of the 3 % most-changed cells of 48-px colour thumbnails. A global mean would hide a spoon or hand entering one corner of the pan; at 1280×720 such an action changed the global mean by less than 1/255. Using the top few percent of cells also ignores single-cell compression noise.

**Candidate sources.** The sources take turns (round robin), so none can use up the 24-frame budget:

1. **Visual events.** There are two kinds:
   - Motion peaks: local maxima above an adaptive threshold (median + 3·MAD, at least 2.0). These catch pouring, stirring and adding.
   - Drift events: the view has moved at least 10/255 away from the last stable reference. These catch gradual changes such as milk reducing or colour darkening. After a drift event, the pipeline picks the calmest frame within the next 2 s, so the frame shows the new state rather than motion blur.
2. **Speech-adjacent frames.** Each segment gets two picks:
   - A "during" pick in `[start − 1 s, end]`: the most active frame, or the frame at mid-segment if nothing moved.
   - A "follow" pick in `(end, end + 6 s]`, but only if something moved.

   The follow window handles "thoda sa ghee" being said seconds before the ghee goes in. The downstream model sees the phrase and the action as separate, timestamped pieces of evidence.
3. **Silent intervals.** These are the gaps of at least 2 s that no speech window covers. Each gap is split into chunks of about 10 s, and the most active frame of each chunk is offered. Silent cooking actions are kept even in videos with a lot of talking.
4. **Anchors.** The first and last informative frames are added for context. They are added after the other sources, so a duplicate anchor never displaces an informative change frame.
5. **Gap fill.** Gaps longer than 15 s are filled. The pipeline does not always spend the whole budget, because each image costs the downstream model tokens and time.

**Filters applied to every pick:**
- Near-duplicates are rejected: a pick within 4/255 of any frame already kept is dropped. A static shot gives one frame.
- Black, blank or blown-out frames are not eligible (mean luma outside 8 to 250, or standard deviation below 4).
- If a neighbouring frame is at least 1.5× sharper, it replaces the pick.

**Trade-offs:**
- Sampling at 0.5 to 0.83 s can miss actions shorter than the interval, and timestamps are accurate only to the sampling interval.
- With global duplicate removal, a pan state that returns to an identical view later is not shown twice.
- Camera shake and pans produce many events. The budget and duplicate removal limit the cost, but some frames may be spent on camera movement.
- The selector detects pixel change only. It does not recognise objects, hands or food.
- Thresholds were tuned on synthetic clips only.

## Setup and commands

Run all commands from the repository root (`d:\Winter Hacks\Virasat`).

```powershell
# 1. Isolated environment (does not modify the root .venv). About 285 MB installed.
$env:UV_CACHE_DIR = "media\.uv-cache"
uv venv media\.venv --python 3.12
uv pip install --python media\.venv\Scripts\python.exe -r media\requirements.txt

# 2. Model: an explicit download, run by hand. It is a free public Hugging Face file;
#    no account, token or charge. small (~480 MB) is recommended on 8 GB RAM.
media\.venv\Scripts\python.exe -m media.setup_model --yes                 # -> media\models\faster-whisper-small (default path)
media\.venv\Scripts\python.exe -m media.setup_model --yes --size tiny     # plumbing checks only

# 3. Simulated tests (no model needed)
media\.venv\Scripts\python.exe -m unittest discover -s media/tests -t . -v

# 4. Real-model tests (opt-in, offline)
$env:HF_HUB_OFFLINE = "1"; $env:VIRASAT_REAL_MODEL_TEST = "1"
$env:VIRASAT_WHISPER_MODEL = "$PWD\media\models\faster-whisper-tiny"      # or omit to use small
$env:VIRASAT_REAL_VIDEO = "C:\path\to\your_own_clip.mp4"                  # optional
media\.venv\Scripts\python.exe -m unittest media.tests.test_real_model -v

# 5. Benchmark (the first run generates media\.tmp\bench-*.mp4 and exits; run again to measure)
media\.venv\Scripts\python.exe -m media.bench 300 1280 720
```

Configuration is through environment variables:

| Variable | Effect |
|---|---|
| `VIRASAT_WHISPER_MODEL` | Model directory, or a model name in the local Hugging Face cache. Default: `media/models/faster-whisper-small` |
| `VIRASAT_WHISPER_DEVICE` | Default `cpu` |
| `VIRASAT_WHISPER_COMPUTE` | Default `int8` |
| `VIRASAT_WHISPER_THREADS` | Default: half the logical CPUs |
| `VIRASAT_WHISPER_LANGUAGE` | e.g. `hi`. Default: auto-detect |
| `VIRASAT_WHISPER_BEAM` | Beam size, default 5 |
| `VIRASAT_WHISPER_PROMPT` | Optional initial prompt, e.g. dish vocabulary to bias spelling |
| `VIRASAT_WHISPER_WORDS` | `0` disables word timestamps |
| `VIRASAT_MAX_FRAMES` | Frame budget, capped at 24 |
| `VIRASAT_FRAME_SIZE` | Output long side in px, 160 to 1920, default 768 |

Model names are always loaded with `local_files_only=True`, so even a name that is not cached never triggers a download.

## Actual test results (Windows 11, Ryzen 5 5500U, Python 3.12.13)

**Simulated suite:** `Ran 38 tests ... OK (skipped=3)`, about 20 s. The 3 skipped tests are the opt-in real-model tests. The suite covers:

| Area | What is checked |
|---|---|
| Valid input | Exact contract shape; Devanagari text preserved; JPEG files and size; workdir contents; `core.validate` accepts a recipe that cites the output; WebM VP9/Opus |
| Invalid or corrupted input | Missing, empty, random bytes, M3U playlist text, truncated MP4, zeroed payload, audio-only, 301 s, 8×8 px, missing workdir |
| 300 s boundary | A 300 s clip with AAC padding is accepted and clamped to 300.0 |
| Missing audio, silent video | No audio stream gives `[]`; digital silence gives `[]` without loading the model, even when the model path is missing |
| Duplicate frames | A static 20 s clip gives exactly 1 frame |
| Significant change | A scene cut at 7 s gives a frame of the new scene between 7.0 and 9.1 s |
| Silent action | Motion at 19 to 21 s between two 12 s speech segments is kept |
| Speech-adjacent action | Motion 3 s after the speech ends is kept |
| Frame limits | Random noise plus 30 segments gives ≤ 24 frames; a budget of 5 gives exactly 5; `VIRASAT_MAX_FRAMES=500` is capped at 24 |
| Timestamp alignment | Each saved frame's encoded time-bar position matches its `at` within 0.12 s; an audio onset at 2.0 s is found at 2.0 ± 0.06 s; audio delayed by 1 s is placed correctly |
| Missing dependencies | No faster-whisper, no PyAV, missing model directory, uncached model name (asserts `local_files_only=True`), transcriber crash, malformed or NaN segments: all raise `RuntimeError` and leave no files behind |
| Unit tests | Segment splitting on word timestamps is verbatim; budget and blank-frame selection logic |

**Root suite in the root `.venv`**, which has no PyAV: `Ran 6 tests ... OK (skipped=1)`. The media test module skips itself there, so it does not break the root suite.

**Real model** (`tiny` INT8, downloaded once by hand into the gitignored `media/models/`, run with `HF_HUB_OFFLINE=1`): `Ran 3 tests ... OK (skipped=1)`.
- A tone-only clip gave `segments: []`.
- Offline Windows TTS speech, preceded by 2 s of silence, gave `[{start 1.74, end 3.58, "Add two spoons of ghee."}, {start 4.28, end 5.72, "Then wait until the milk dries."}]`.
- The user-clip test was skipped because no clip was supplied.

**Measured resources:**

| Run | Wall time | Peak working set | Frames |
|---|---|---|---|
| 300 s, 1280×720, 30 fps H.264 + AAC, stub transcriber (decode + selection only) | 13.8 s | 146 MB (36 MB before) | 24 |
| 40.1 s TTS speech, 640×360, `tiny` model including load, beam 5 + word timestamps | 19.0 s | 283 MB | 3 |
| Same, beam 1 and no word timestamps | 23.1 s | 257 MB | 4 |

The beam 1 run was not faster. I did not investigate why, and with one run each the difference is within run-to-run noise.

**Not measured:**
- The `small` model's speed and RAM, because I did not download it.
- 4K input.
- Real Hindi or Hinglish speech. No recordings were available, and only the English voices David and Zira are installed for local TTS.

## Resource considerations

- Decoding uses FFmpeg's automatic frame or slice threading. Every frame is decoded, so cost grows with resolution and frame rate. 4K at 60 fps is accepted but will be several times slower than the 720p result above.
- Analysis memory is bounded by the roughly 360 samples. Candidate JPEGs take about 10 to 30 MB of disk inside `workdir` during a run.
- The Whisper model stays cached in the process after the first request, so later uploads skip the load time. On a 4-thread server you might set `VIRASAT_WHISPER_THREADS=4`, leaving headroom for the local LLM adapter.
- The model is never loaded for videos without audio or with digitally silent audio.

## Known limitations

- **Hindi and Hinglish are not verified with real speech.** Whisper often writes Hindi in Devanagari, and its output for Hinglish switches between Devanagari and romanised English. The text is kept exactly as produced, and setting `VIRASAT_WHISPER_LANGUAGE=hi` or adding a prompt can steer it. `tiny` and `base` are weak for Hindi; use `small`, or `medium` if the time allows.
- Whisper can still hallucinate on music or noise. The built-in Silero VAD, `condition_on_previous_text=False` and the default no-speech thresholds reduce this but do not remove it. The pipeline does not edit or filter transcript text.
- Only digital silence skips transcription. Room noise goes to the model, and the VAD usually returns nothing for it.
- Rotation handling follows the display-matrix convention in the PyAV and FFmpeg docs but has not been checked on a real rotated phone clip.
- Frames without timestamps fall back to frame count divided by frame rate, which is approximate for variable-frame-rate video. Audio overlaps are appended rather than merged.
- FFmpeg may conceal mid-stream corruption. In that case extraction succeeds with whatever decoded, and the test accepts either outcome.
- A clip up to 0.5 s over 300 s, typically from AAC padding, is accepted with its duration reported as 300.0, and speech after 300 s is clamped.
- Frame selection uses pixel statistics only. Thresholds come from synthetic clips and should be checked on real cooking footage.

## Integration requirements (for Codex and Section C)

1. **Python environment.** `core.analyze` imports `media.pipeline` in the server's interpreter, and the root `.venv` currently has no PyAV, NumPy, Pillow or faster-whisper. Either:
   - install `media/requirements.txt` into the server environment, or
   - run `server.py` with an interpreter that has both the media and the agents requirements.

   Without this, uploads return 503 because the import fails.
2. **Model.** Run `python -m media.setup_model --yes` once, or set `VIRASAT_WHISPER_MODEL`. I also recommend setting `HF_HUB_OFFLINE=1` for the server process. If the model is missing, any upload with audio gets a `RuntimeError` and a 503.
3. **Citations (Section C).**
   - Visual evidence must use a `frames[].at` value exactly as returned. Values are rounded to 0.01 and come from the JSON numbers.
   - Speech evidence must use a substring of `segments[].text` and an `at` value inside `[start, end]`. Long segments are already split at about 8 s on word timestamps, so a phrase's segment start is close to when it was said.
   - Frame files are `workdir / frames[i]["path"]`.
4. **Synchronous processing.** `extract` runs synchronously; the server's single processing slot and 60 s socket timeout apply to the upload phase. A 300 s clip with `small` on this laptop will probably take several minutes. Expect a long synchronous request; I have not measured the actual duration.
5. **Nothing was changed outside `media/`.** No commits, deployments, credentials or cloud calls were made. The only network use was package installation from PyPI and the one manual `tiny` model download, both free.
