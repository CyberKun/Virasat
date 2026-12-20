# Local development and verification

[Install and start Virasat](../README.md#running-the-real-pipeline-locally) before running the app. Keep the Python API private. The test commands below assume the project environment is active.

## Choose an upload mode

- Cooking notes extracts timestamped sentences and asks local Qwen about one visible action when it finds a matching frame. An action match does not verify an amount or establish when cooking is complete.
- Detailed notes is under **Other options** on the local upload page. It checks up to three different steps, one frame per call. Each step keeps its own spoken and visual timestamps. A gesture can be replayed to ask the family about a quantity. It cannot measure that quantity. [Timing and selection rules](../evaluation/adaptive.md)
- Spoken notes skips vision. All three notes modes use phrase matching and may omit directions or retain transcription errors. Notes are drafts, with pan checks disabled.
- Full recipe generates steps, checks them against the recording and enables live photo checks. On supported Windows installs the local Qwen runner keeps Hindi directions in the cook’s transcribed words and selects checkpoints for review. Transcription errors can carry through. Repeated on-screen measurements are retained separately. If generation fails, spoken notes are shown when available. A clip without usable spoken directions may fail. See [current results](recipe-validation.md) and the [test procedure](full-validation.md).

## Development server and tests

From `web`, use Node.js 24 and run `npm ci` if dependencies are missing. Run `npm run typecheck`, `npm test` and `npm run build` to check the frontend.

For a Windows shortcut, use `.\local.ps1` in the repo root and `npm.cmd run dev` inside `web` in a second terminal. Open http://127.0.0.1:5173/upload. The launcher also accepts Python arguments, for example `.\local.ps1 -m unittest test_draft`.

This development server only loads agents/local_pipeline.py for inference. It never selects the Bedrock adapter, even if VIRASAT_ALLOW_CLOUD is set. This does not control Kiro subscriptions or other AWS resources.
From the repository root with Python 3.12 run `python -m unittest -v` and `python server.py`. On Windows you can use `.\.venv\Scripts\python.exe`.

The local API is for a single developer on loopback. Keep the server private. See contracts/ for sample responses.

## Evidence checks
The API checks for nonempty evidence and matches quoted speech to timestamped segments or visual citations to frame timestamps. These checks do not establish that a visual interpretation or cooking instruction is correct. The cook should verify ambiguous steps.

## Benchmark fixtures

The walkthrough uses prepared notes from a licensed 75-second recording. The homepage and cookbook never request the video. The local and static builds include a captioned MP4 playback copy in `web/static`.

Run `node web/prepare-clip.mjs` from the repository root before Python checks that need the original WebM excerpt. This verifies the checksum and assembles six parts for local tests. See [media validation and credits](media-validation.md).

## Verify the evidence

For Hindi, Hinglish and English text, run `python -m unittest media.tests.test_directions test_draft`. The parser scored 24/25 on the final synthetic set before tuning. After fixing the order of actions in “gud daalne se pehle aanch band kar dena”, it passes all 153 sentence cases and 18 grouping cases. These tests start with text. The earlier [four-video Hindi benchmark](hindi-benchmark.md) measures word errors on selected audio windows. [Test history](dev-log/media/implementation.md)

Run `python evaluate.py` with Python 3.12. This replays four saved transcripts in seconds without installing models, contacting a service or using credentials. [Benchmark method and results](../evaluation/README.md) · [Machine-readable extraction run](../evaluation/decode.json) · [Recorded pasta notes](../contracts/pasta.json) · [Hindi recording benchmark](performance.md)

## Speech configuration

For spoken clips, set `VIRASAT_WHISPER_MODEL` to an installed faster-whisper model directory. The default is `media/models/faster-whisper-small`. For a smoke test with the optional Tiny weights already present, use the following from the repository root in PowerShell.

```powershell
$env:HF_HUB_OFFLINE = "1"
$env:VIRASAT_WHISPER_MODEL = (Resolve-Path media/models/faster-whisper-tiny).Path
python -m unittest test_integration -v
```

The integration test uses synthetic video, a fixed transcript and scripted model answers. To exercise actual speech recognition separately, set `VIRASAT_REAL_MODEL_TEST=1` and `VIRASAT_REAL_VIDEO` to your own local clip and run `python -m unittest media.tests.test_real_model -v`. Keep personal recordings out of Git.

Recipe generation and photo checks also require a running local Ollama server with a locally installed vision model (default `qwen3-vl:2b`). The media selector uses the smaller of its own frame budget and the local vision budget so short actions are considered before the final selection. See the [agent configuration](dev-log/agents/HANDOFF.md) and [media configuration](dev-log/media/HANDOFF.md) notes.

## Motion checks and Strands

The [note builder](../agents/draft.py) selects
frames within a budget and invokes the [Strands provider](../agents/strands_provider.py).
The recorded pasta example used the SDK's Ollama integration. In the current
quick and detailed modes, the default Qwen model with thinking disabled uses
`MotionModel`. It calls the local Ollama `/api/generate` endpoint directly or,
for supported pours and additions, a [temporary Windows runner](performance.md).
Those motion requests do not use the SDK’s `OllamaModel.stream` method.
The [Ollama adapter](../agents/ollama_local.py) checks for a local model before
the [observer](../agents/brief.py) streams its response. A matching action helps
locate the right moment. It cannot confirm a quantity or doneness.

With the local models installed and clip prepared, run `python show_strands.py`
to repeat the analysis. The command reports the SDK version, model, elapsed
time and matched evidence. It never substitutes the saved output for a failed
run. To verify an actual SDK call, follow the [Strands execution instructions](demo-runbook.md#show-aws-strands-running-locally).

## Local integrations

The default inference path stays on `auto`. On the supported Windows Ollama installation,
`VIRASAT_LOCAL_ENGINE=strands-compact` runs observation, composition, verification
and Cooking Rescue through tool-free Strands Agents. The separate `strands`
Ollama adapter remains experimental on this laptop.

Cookbook search now includes ingredients, instructions, cues and family answers.
Browser search works on its own. On a local installation, the optional
[OpenSearch adapter](../integrations/opensearch/README.md) uses Cedar to restrict
temporary copies to the session and fields you authorize. The public site has
no search service connection. The [SAM CLI harness](../integrations/sam/README.md)
can validate job plans locally. The host still runs the models.
See [Local integrations](local-integrations.md), [Routing and search](routing-and-search.md)
and the [proposed AWS demo budget](aws-demo-budget.md).
