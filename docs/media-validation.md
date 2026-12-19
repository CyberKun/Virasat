# Cooking video checks · 19 December 2026

## Local vision follow-up

Run `python review_clip.py private/pasta-75.webm --brief` with the local Whisper Tiny weights and Ollama serving qwen3-vl:2b. The CLI saves an extract under `private/reviews/pasta-75/brief/recipe.json`. The standard six-frame attempt exceeded the 300-second read timeout and two-frame structured generation returned empty output.

The brief mode uses the last matched frame. Qwen through Strands identified stirring at 68.50 s. A deterministic English verb matcher retained the transcript “Combine them.” at 68.43 s. This tests action agreement only. It cannot establish ingredient identities, quantities or readiness, and does not validate a full recipe. The question about when to move on is a fixed prompt. This experiment is separate from the normal upload workflow.

## Initial extraction

Whisper Tiny (CPU INT8), offline, six selected frames per clip. Originals and observations stay under the Git-ignored private directory. Times are decoded durations.

| File | Source and usage terms | Seconds | Transcript segments | Frames loaded |
|---|---|---:|---:|---:|
| pasta-75.webm | [Cooking with Laura Homemade Pasta](https://commons.wikimedia.org/wiki/File:Cooking_with_Laura_Homemade_Pasta.webm), Northampton Community Television, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). First 75 seconds remuxed | 75.01 | 11 | 6 |
| Stirring_Fried_Rice_in_a_Pan.webm | [Stirring Fried Rice in a Pan](https://commons.wikimedia.org/wiki/File:Stirring_Fried_Rice_in_a_Pan.webm), Uthman salma, [CC0](https://creativecommons.org/publicdomain/zero/1.0/) | 7.41 | 0 | 6 |
| Cooking_spaghetti.webm | [Cooking spaghetti](https://commons.wikimedia.org/wiki/File:Cooking_spaghetti.webm), Grahamss, [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | 109.89 | 0 | 6 |
| smoothie.webm | [Peach Yogurt Smoothie](https://commons.wikimedia.org/wiki/File:Peach_Yogurt_Smoothie_Ages_6-18_English_Rd3_(52197024312).webm), USDAgov, US public domain | 67.97 | 1 | 6 |

The pasta excerpt is the useful speech fixture. At 68.50 s the cook is visibly mixing in a bowl. Whisper's segment from 68.43 to 69.55 s says “Combine them.” This is one manual spot check. The excerpt ends mid-instruction. The smoothie yielded only “Thank you.” It initially failed when PyAV identified the AV1 decoder as libdav1d, then passed after adding the alias. No recipe generation or Hindi transcription was validated here.

To repeat the pasta test in PowerShell from the repository root with the clip and Tiny weights installed:

```powershell
$env:HF_HUB_OFFLINE = "1"
$env:VIRASAT_WHISPER_MODEL = (Resolve-Path media/models/faster-whisper-tiny).Path
$env:VIRASAT_MAX_FRAMES = "6"
$env:VIRASAT_REAL_MODEL_TEST = "1"
$env:VIRASAT_REAL_VIDEO = (Resolve-Path private/pasta-75.webm).Path
python -m unittest media.tests.test_real_model.RealModel.test_user_supplied_clip -v
```

### Local photo check, 19 December 2026

One live Qwen3-VL 2B check used the pasta frame at 68.50 s against the
illustrated halwa reduction step (s2). After 75.875 s the parser reported
an incomplete answer and Virasat returned `uncertain`. This demonstrates
abstention only. The model did not establish a dish mismatch. Wet and dry
halwa decisions have only been tested with simulated replies. Use the
labelled illustrated examples for a timed demo.
