# What the pasta example demonstrates

At **68.43 s** the speaker says “Combine them.” At **68.50 s**, Qwen3-VL 2B described the action as stirring. The frame falls inside the 68.43–69.55 s speech segment. This is a single example of two sources agreeing about an action. It does not measure ingredient accuracy, readiness or a beginner's success.

## Repeat the checks

From the repository root, run `python evaluate.py` to replay the four included observation files. This checks the speech extraction rules and exact quote references without audio decoding, a network connection or a vision model. It returns a nonzero exit code on regression. Run `python -m unittest test_evaluation` for additional checks, including the saved visual citation. Tests that mock the media pipeline require NumPy.

For a fresh decode use `python evaluate.py --decode` after installing the project dependencies, provisioning local faster-whisper-tiny weights in `media/models/faster-whisper-tiny` and obtaining the [licensed source clips](../docs/media-validation.md). The pasta excerpt comes from `web/public/laura-pasta-75.webm`. Place the three other originals under `private/` using the names listed there. Input hashes are checked before decoding. No files are fetched automatically. Add `--save` only to refresh the matching report.

## Measured locally on 19 December 2026

| Clip | Duration | Decoding, frame selection and transcription | Segments | Notes |
|---|---:|---:|---:|---:|
| Pasta excerpt | 75.01 s | 16.83 s | 11 | 4 |
| Spaghetti | 109.89 s | 6.12 s | 0 | 0 |
| Fried rice | 7.41 s | 0.91 s | 0 | 0 |
| Peach smoothie | 67.97 s | 8.36 s | 1 | 0 |

These are single sequential CPU measurements using Whisper Tiny and six selected frames per clip. They exclude Qwen inference, uploads and browser rendering. The [decode report](decode.json) and [fixture replay](replay.json) distinguish those runs.

Five quoted fragments support four pasta notes. The quantity spans two segments. The checks cover semolina, one flour ratio, the joined quantity, combining, and excluding the cut-off final sentence. The other three transcripts contained either silence or only “Thank you.” They test whether the extractor invents spoken instructions. They do not test if Whisper missed real speech.

The samples informed development. They are regression fixtures, not a held-out accuracy study. The included JSON files contain only timestamps, frame names and transcribed words from the credited clips. The pasta excerpt ends before a complete recipe. Live Hindi/Hinglish speech, pan rescue and complete recipe generation need separate evaluation.
# Evidence and frame selection checks

On 19 December 2026, a fresh local quick analysis of the bundled 75-second pasta
excerpt took 87.22 seconds with other tests running. Whisper Tiny and the
Strands Ollama adapter with Qwen3-VL 2B produced four notes. The spoken
instruction at 68.43 s matched a frame labelled “stirring” at 68.50 s.
This single run confirms a match. It cannot establish a speed improvement.

The quick path sends at most one frame for a supported verb with overlapping
speech. The full path now sends at most one speech-selected frame and rejects
visual citations to other frames. Live full recipe generation and photo rescue
remain experimental. The public recording uses saved notes.

Run `python -m unittest test_recipe_evidence agents.tests.test_cues agents.tests.test_frame_budget media.tests.test_asr_score`
in the project environment for synthetic checks and saved observations.
For a recording you can use, run
`python score_clip.py private/input.mp4 private/reference.json`.
Supply a hand-checked JSON array of objects with start and end in seconds
and text in the original script. The script compares auto-detection with
forced Hindi. It prints metrics without transcript text. No real Hindi
audio accuracy has been measured yet.
