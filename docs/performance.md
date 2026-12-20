# Local speed and reliability checks

For the latest five-recording results, see [Sprint 14 validation](sprint14-validation.md).

From the repository root, activate the Python environment configured for [Hindi notes](hindi-ocr.md). Start local Ollama. Set `VIRASAT_REAL_VIDEO` to a local clip you can process. Run each test in a fresh Python process with the same computer load and model state. For cold runs, wait for the model to leave `ollama ps` between measurements.

```powershell
python benchmark_pipeline.py "$env:VIRASAT_REAL_VIDEO"
```

The default is Hindi Detailed notes. Use `--mode quick`, `--mode speech` or `--auto` for other paths. The command deletes temporary frames after analysis and prints timing and counts. Extraction includes decoding, transcription and OCR. The Windows Python peak working set excludes model servers. Compare one change at a time. For the earlier settings, set `VIRASAT_WHISPER_THREADS=3` and `VIRASAT_COMPACT_VISION=0` in the process environment.

## What changed

Explicit Hindi mode caps Whisper at four CPU threads and respects lower settings. When all selected actions are additions, pours or mixing, compatible Windows installations can run the same local Qwen3-VL 2B weights with a smaller image token budget. This path uses the Ollama bundle’s llama-server executable and requires successful local model preflight. One temporary offline runner serves the selected frames on authenticated loopback. The application closes it after the draft, including on an inference error. This path does not pull weights.

The default Ollama route remains available for other actions, nonstandard installations and startup failures. Set `VIRASAT_COMPACT_VISION=0` to disable the temporary runner, especially if another loaded model leaves little free memory. If vision fails, speech notes remain available. Lower image detail can miss small actions. A match supports motion only.

## One 252.68-second Hindi clip

Both cold runs used the default six candidate frames and two visual checks on a Ryzen 5 5500U. Neither reused transcripts or generated answers.

| Phase | Earlier settings | Optimized |
|---|---:|---:|
| Decode | 14.58 s | 18.06 s |
| Speech | 215.57 s | 210.93 s |
| OCR | 1.88 s | 1.96 s |
| Visual checks combined | 156.70 s | 22.69 s |
| Total | 389.90 s | 255.05 s |
| Python peak working set | 722.8 MiB | 723.9 MiB |
| Vision process peak working set | 2194.9 MiB | 2341.2 MiB |

The recipe and observations were identical. Two more vision and draft runs on the extracted frames took 20.90 s and 19.65 s. A static control was misclassified as chopping, which did not support a narrated addition. These timings and checks cover one video. Repeat on different footage before generalizing.
