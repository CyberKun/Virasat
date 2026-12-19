# Virasat

[Open the public HTTPS demo](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/) · [Explore the winter recipe](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/?view=winter)

Virasat helps a first-time cook replay the moment behind a family recipe. It pairs spoken directions with video evidence and lets the family fill in what the cook left unsaid.

![Virasat’s winter kitchen asks when to add sugar and shows milk pooling around grated carrots in the pan.](docs/screenshots/winter-kitchen.png)

## Cooking on a phone

| Hindi and English notes | Measurements and timestamps | Dadi’s Andaaza |
|:---:|:---:|:---:|
| ![Step 6 explains how to check the milk before adding sugar.](docs/screenshots/halwa.png) | ![Seven ingredient amounts link back to the moments they appeared on screen.](docs/screenshots/measurements.png) | ![A scripted example asks how much sugar the family used and offers a custom answer.](docs/screenshots/andaaza.png) |

The winter reader starts at the milk reduction question. Explore 14 reviewed notes, check timestamps on [Kabita’s Kitchen](https://www.youtube.com/watch?v=Itmgm80jDJA), and save family answers in this browser. The public build uses a curated [winter snapshot](contracts/winter.json) with Hindi summaries and editorial English instructions. The creator’s video, frames and raw transcript stay out of the package. The third mobile screenshot shows a scripted Dadi’s Andaaza question from the illustrated walkthrough. Upload analysis requires the local backend.

## How Virasat checks a cooking action

In the recorded pasta example, Whisper transcribed “Combine them” at **68.43 s**.
The **AWS Strands Agents SDK** sent one frame to a local vision model, which
reported “stirring” at **68.50 s**. The illustrated winter halwa lesson shows
how a cook can use a stopping cue. Its answers are hand-written.

```mermaid
flowchart LR
  A[Cooking video] --> B[Local Python API]
  B --> C[Whisper transcript]
  B --> D[Candidate frames]
  C --> E[Speech-guided selection]
  D --> E
  E -->|Selected frames| F[Strands provider]
  F --> G[Local Qwen via Ollama or compact runner]
  C --> H[Evidence checks]
  G --> H
  H --> I[React cooking notes]
  I -->|Optional text only| J[Family vault]
  style F fill:#ffb547,color:#241b12,stroke:#8d4800
```

**Check the AWS integration.** The [note builder](agents/draft.py) selects
frames within a budget and invokes the [Strands provider](agents/strands_provider.py).
The recorded pasta example used the SDK's Ollama integration. In the current
quick and detailed modes, the default Qwen model with thinking disabled uses
`MotionModel`. It calls the local Ollama `/api/generate` endpoint directly or,
for supported pours and additions, a [temporary Windows runner](docs/performance.md).
Those motion requests do not use the SDK’s `OllamaModel.stream` method.
The [Ollama adapter](agents/ollama_local.py) checks for a local model before
the [observer](agents/brief.py) streams its response. A matching action helps
locate the right moment. It cannot confirm a quantity or doneness.

With the local models installed and clip prepared, run `python show_strands.py`
to repeat the analysis. The command reports the SDK version, model, elapsed
time and matched evidence. It never substitutes the saved output for a failed
run. [Build timeline](docs/timeline.md) · [Submission write-up](docs/submission.md)

## Evidence, tools and reuse

- **Dadi’s Andaaza** uses rules. For example, an unnamed second measure prompts a question even when the first ingredient is clear. [Hindi and Hinglish examples](docs/hindi-ocr.md) explain what the rules can miss.
- **Privacy.** The family vault stores text in this browser without encryption. Anyone with access to the same browser profile can read it. Use a sample answer on shared devices and remove the saved copy afterwards.
- **Development tools.** We used Kiro and ChatGPT/Codex for planning, implementation, testing and documentation. Gemini reviewed the project. The runtime models are Whisper and Qwen3-VL.
- **Reuse.** The [MIT license](LICENSE) covers the contributors’ original code. Third-party media, model weights, fonts and dependencies retain their own terms. See [media credits](docs/media-validation.md) and [development history](docs/timeline.md).

## Try the demo without a model

On the [public site](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/?view=winter),
compare steps 6 and 8, add a family note and reopen it in Vault.
See [public QA and build instructions](docs/public-qa.md) for the tested screen sizes and limitations.

From `web`, run `npm ci` and then `npm run dev` with Node.js 24. Open
[the recording](http://127.0.0.1:5173/recording). Play “Combine them” and
compare the cook's words with the frame. In the [illustrated walkthrough](http://127.0.0.1:5173/demo),
try **Example: too wet** and then **Example: ready**. Both examples use bundled
assets. The halwa answers are scripted. New uploads and real photo checks
require the local API and models.

The recording is stored in six binary parts to fit the publication transport.
The dev and build scripts assemble it locally and verify its SHA-256 digest.
For a Python-only test run `node web/prepare-clip.mjs` once from the repository root.

## Try the family vault

Open `/recording` and choose **Save a family copy**. Give it a title, add a memory
and correct a step. Save, refresh, then open `/vault`. Family changes appear
beside the original instructions and the timestamped evidence stays intact.
Photo checks are disabled on corrected steps.

Saving is optional. The vault stores plain text in the current browser profile
for this site. Anyone using that profile can read it. Clearing site data removes
the copies. Uploaded videos and pan photos are excluded, so saved uploads have
timestamps without playback. The bundled pasta example remains playable.

## Verify the evidence

For Hindi, Hinglish and English text, run `python -m unittest media.tests.test_directions test_draft`. The parser scored 24/25 on the final synthetic set before tuning. After fixing the order of actions in “gud daalne se pehle aanch band kar dena”, it passes all 153 sentence cases and 18 grouping cases. These tests start with text. The separate winter demo used one Hindi recording. Word-level accuracy remains unmeasured. [Test history](media/SPRINT2.md)

Run `python evaluate.py` with Python 3.12. This replays four saved transcripts in seconds without installing models, contacting a service or using credentials. [Benchmark method and results](evaluation/README.md) · [Machine-readable extraction run](evaluation/decode.json) · [Recorded pasta notes](contracts/pasta.json) · [Hindi recording benchmark](docs/performance.md)

## Local development
Open `/recording` in the web app for an offline playback of the four notes extracted from a narrated pasta clip. It starts at the mixing cue. The separate `/demo` halwa example is hand-written. [Cooking with Laura Homemade Pasta](https://commons.wikimedia.org/wiki/File:Cooking_with_Laura_Homemade_Pasta.webm) by Northampton Community Television, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/), was trimmed to 75 seconds and transcribed for this example.
On Windows with dependencies installed, use `.\local.ps1` in the repo root and `npm.cmd run dev` inside `web` in a second terminal. Open http://127.0.0.1:5173/upload. The launcher also accepts Python arguments, for example `.\local.ps1 -m unittest test_draft`.

**Upload modes**

- Cooking notes extracts timestamped sentences and asks local Qwen about one visible action when it finds a matching frame. An action match does not verify an amount or establish when cooking is complete.
- Detailed notes is under **Other options** on the local upload page. It checks up to three different steps, one frame per call. Each step keeps its own spoken and visual timestamps. A gesture can be replayed to ask the family about a quantity. It cannot measure that quantity. [Timing and selection rules](evaluation/adaptive.md)
- Spoken notes skips vision. Both notes modes use phrase matching and may omit directions or retain transcription errors. Notes are drafts, with pan checks disabled.
- Full recipe attempts structured generation and verification. If generation fails, spoken notes are shown when available. A clip without usable spoken directions may fail.

This development server only loads agents/local_pipeline.py for inference. It never selects the Bedrock adapter, even if VIRASAT_ALLOW_CLOUD is set. While local inference is unavailable, use the labelled sample. This does not control Kiro subscriptions or other AWS resources.
From the repository root with Python 3.12 run `python -m unittest -v` and `python server.py`. On Windows you can use `.\.venv\Scripts\python.exe`. GET http://127.0.0.1:8765/api/demo for a hand-written development example. No recording, model output or evaluation results are represented by these fixtures.

The local API is for a single developer on loopback. Keep the server private. See contracts/ for sample responses.

## Evidence checks
The API checks for nonempty evidence and matches quoted speech to timestamped segments or visual citations to frame timestamps. These checks do not establish that a visual interpretation or cooking instruction is correct. The cook should verify ambiguous steps.

## Running the real pipeline locally
For Hindi cooking videos, see [Hindi narration and on-screen measurements](docs/hindi-ocr.md).
See [local speed and reliability checks](docs/performance.md) for the benchmark command, Windows vision optimization and fallback settings.

Use a single Python 3.12 environment with both sets of dependencies in the root `requirements.txt`. Launch the backend with that interpreter. The labelled sample works independently of the models.

For spoken clips, set `VIRASAT_WHISPER_MODEL` to an installed faster-whisper model directory. The default is `media/models/faster-whisper-small`. For a smoke test with the optional Tiny weights already present, use the following from the repository root in PowerShell.

```powershell
$env:HF_HUB_OFFLINE = "1"
$env:VIRASAT_WHISPER_MODEL = (Resolve-Path media/models/faster-whisper-tiny).Path
python -m unittest test_integration -v
```

The integration test uses synthetic video, a fixed transcript and scripted model answers. To exercise actual speech recognition separately, set `VIRASAT_REAL_MODEL_TEST=1` and `VIRASAT_REAL_VIDEO` to your own local clip and run `python -m unittest media.tests.test_real_model -v`. Keep personal recordings out of Git.

Recipe generation and photo checks also require a running local Ollama server with a locally installed vision model (default `qwen3-vl:2b`). The media selector uses the smaller of its own frame budget and the local vision budget so short actions are considered before the final selection. See `agents/HANDOFF.md` and `media/HANDOFF.md` for configuration.
