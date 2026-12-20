# Virasat · विरासत

**What if a cookbook could speak?** A first-time cook hears “combine them.” A turn of the fork shows how. Virasat turns narrated cooking videos into recipes you can replay, question and keep.

**[Try the interactive walkthrough](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/?view=walkthrough)** · [Open Winter Kitchen](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/) · [Winter Hacks submission](docs/submission.md) · [See the Strands run](docs/demo-runbook.md#show-aws-strands-running-locally)

Replay a licensed recording, jump to a cooking step and save a family answer in your browser. The walkthrough uses saved evidence. [Run locally](#running-the-real-pipeline-locally) to generate recipes or check photos.

[![Winter Kitchen with Create recipe and See how it works](docs/screenshots/cookbook-home.png)](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/)

## Try it in one minute

1. **Listen.** In the walkthrough, play the instruction at 0:30. Which two flours does Laura name?
2. **Watch.** Choose **Watch the action**. Laura says “Combine them” at 68.43 seconds. The frame at 68.50 seconds shows stirring.
3. **Add a note.** Replay the line about two cups. Record the amount for each flour, save to **My cookbook**, then search for a word in your answer.

[![Compare the spoken instruction with the stirring frame](docs/screenshots/walkthrough.png)](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/?view=walkthrough)

When someone says *thoda sa* while pouring, the camera helps locate the gesture. The quantity may still be unclear. **Dadi’s Andaaza** flags gaps and keeps family answers beside the evidence. In the [winter halwa example](docs/submission.md#what-the-camera-adds), a pour falls between two ingredient labels. Keeping their timestamps separate lets the cook decide which ingredient went in.

<table>
  <tr>
    <th width="33%">Local video selection</th>
    <th width="33%">Public action replay</th>
    <th width="33%">Public family note</th>
  </tr>
  <tr>
    <td align="center"><img src="docs/screenshots/create-mobile.png" width="260" alt="Choose a local video"></td>
    <td align="center"><img src="docs/screenshots/walkthrough-mobile.png" width="260" alt="Check the action"></td>
    <td align="center"><img src="docs/screenshots/answer-mobile.png" width="260" alt="Answer the quantity question"></td>
  </tr>
</table>

[See a saved answer](docs/screenshots/saved-answer.png) · [Search the cookbook](docs/screenshots/cookbook-search.png) · [Public site verification](docs/public-qa.md)

## Sprint 14 results

| Local check | Observed result |
| --- | --- |
| Full recipe generation | Five recordings produced 59 steps, including a previously missed paneer instruction about butter and heat. |
| Save and reopen | All 59 speech citations retained their text and timestamps. This does not establish recipe completeness. |
| Hindi speech | 37 word errors in 233 reference words across eight development excerpts (15.9%). |
| On-screen quantities | All nine reviewed paneer readings matched the reference. |
| Photo checks | All five automatically selected checks returned uncertain. Four separate controls with fixed cues matched their expected decisions. |

[Methods, timings and limitations](docs/sprint14-validation.md) · [Sprint 13 baseline](docs/sprint13-validation.md)

## Create your first recipe

1. [Run Virasat locally](#running-the-real-pipeline-locally). Open [Create recipe](http://127.0.0.1:5173/upload) and select an MP4, MOV or WebM up to five minutes and 200 MB.
2. Select Hindi or Hinglish for that narration, then choose a mode. Start with cooking notes. Review the draft against the video before relying on it.
3. Answer any Dadi’s Andaaza questions, edit your copy and save it. Open **My cookbook** in the same browser and on the same site to find it again.

The [static build](docs/public-qa.md) has a setup guide and browser-local cookbook. It cannot process uploads or photos. The local app and a hosted site have separate storage. Saved recipes keep text and timestamps only. Clearing site data removes those copies.

[Local walkthrough](docs/demo-runbook.md)

## How Virasat checks a cooking action

```mermaid
flowchart TD
  A[Cooking video] --> B[Local Python API]
  B --> C[Whisper or Hindi IndicConformer transcript]
  B --> D[Candidate frames]
  C --> E[Speech-guided selection]
  D --> E
  D --> K[Tesseract screen readings]
  E -->|Optional| F[AWS Strands Agents]
  F --> G[Local Qwen3-VL 2B]
  E -->|Default local adapter| G
  C --> H[Evidence checks]
  G --> H
  K --> H
  H --> I[React recipe viewer]
  I -->|Optional text only| J[My cookbook]
  style F fill:#ffb547,color:#241b12,stroke:#8d4800
```

**AWS Strands Agents** served four calls in a [separate local run](docs/demo-runbook.md#show-aws-strands-running-locally) with Qwen3-VL 2B. The agent observed the frame, composed the recipe, verified the evidence and reviewed a photo. The photo result was uncertain. No paid cloud inference was used.

<details>
<summary>How the earlier SDK stream and the default motion check differ</summary>

The [note builder](agents/draft.py) selects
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
run. To verify an actual SDK call, follow the [AWS Strands recording instructions](docs/demo-runbook.md#show-aws-strands-running-locally).

</details>

[Build timeline](docs/timeline.md) · [Submission write-up](docs/submission.md)

## Local integrations

The default inference path stays on `auto`. On the supported Windows Ollama installation,
`VIRASAT_LOCAL_ENGINE=strands-compact` runs observation, composition, verification
and Cooking Rescue through tool-free Strands Agents. The separate `strands`
Ollama adapter remains experimental on this laptop.

Cookbook search now includes ingredients, instructions, cues and family answers.
Browser search works on its own. On a local installation, the optional
[OpenSearch adapter](integrations/opensearch/README.md) uses Cedar to restrict
temporary copies to the session and fields you authorize. The public site has
no search service connection. The [SAM CLI harness](integrations/sam/README.md)
can validate job plans locally. The host still runs the models.
See [Sprint 11](docs/sprint11-validation.md), [Sprint 12](docs/sprint12-validation.md)
and the [proposed AWS demo budget](docs/aws-demo-budget.md).

## Evidence, tools and reuse

- **Dadi’s Andaaza** uses rules. For example, an unnamed second measure prompts a question even when the first ingredient is clear. [Hindi and Hinglish examples](docs/hindi-ocr.md) explain what the rules can miss.
- **Privacy.** The cookbook stores text in this browser without encryption. Anyone with access to the same browser profile can read it. Use a sample answer on shared devices and remove the saved copy afterwards.
- **Development tools.** We used Kiro and ChatGPT/Codex for planning, implementation, testing and documentation. Gemini reviewed the project. Local models include Whisper, Hindi IndicConformer and Qwen3-VL.
- **Reuse.** The [MIT license](LICENSE) covers the contributors’ original code. Third-party media, model weights, fonts and dependencies retain their own terms. See [media credits](docs/media-validation.md) and [development history](docs/timeline.md).

## Running the real pipeline locally

For a first Windows setup, install Python 3.12, Node.js 24 and Ollama. Start Ollama. From the repository root in PowerShell, run these commands once. The model downloads require internet access.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\local.ps1 -m media.setup_model --yes --size small
ollama pull qwen3-vl:2b
npm.cmd --prefix web ci
node web/prepare-clip.mjs
```

Run `.\local.ps1` from the repository root on Windows. In a second terminal run `npm.cmd run dev` from `web`. Open [Virasat](http://127.0.0.1:5173/). Keep both terminals running during analysis.

For Hindi cooking videos, see [Hindi narration and on-screen measurements](docs/hindi-ocr.md).
See [local speed and reliability checks](docs/performance.md) for the benchmark command, Windows vision optimization and fallback settings.

Use a single Python 3.12 environment with both sets of dependencies in the root `requirements.txt`. Launch the backend with that interpreter.

For spoken clips, set `VIRASAT_WHISPER_MODEL` to an installed faster-whisper model directory. The default is `media/models/faster-whisper-small`. For a smoke test with the optional Tiny weights already present, use the following from the repository root in PowerShell.

```powershell
$env:HF_HUB_OFFLINE = "1"
$env:VIRASAT_WHISPER_MODEL = (Resolve-Path media/models/faster-whisper-tiny).Path
python -m unittest test_integration -v
```

The integration test uses synthetic video, a fixed transcript and scripted model answers. To exercise actual speech recognition separately, set `VIRASAT_REAL_MODEL_TEST=1` and `VIRASAT_REAL_VIDEO` to your own local clip and run `python -m unittest media.tests.test_real_model -v`. Keep personal recordings out of Git.

Recipe generation and photo checks also require a running local Ollama server with a locally installed vision model (default `qwen3-vl:2b`). The media selector uses the smaller of its own frame budget and the local vision budget so short actions are considered before the final selection. See `docs/dev-log/agents/HANDOFF.md` and `docs/dev-log/media/HANDOFF.md` for configuration.

**Upload modes**

- Cooking notes extracts timestamped sentences and asks local Qwen about one visible action when it finds a matching frame. An action match does not verify an amount or establish when cooking is complete.
- Detailed notes is under **Other options** on the local upload page. It checks up to three different steps, one frame per call. Each step keeps its own spoken and visual timestamps. A gesture can be replayed to ask the family about a quantity. It cannot measure that quantity. [Timing and selection rules](evaluation/adaptive.md)
- Spoken notes skips vision. All three notes modes use phrase matching and may omit directions or retain transcription errors. Notes are drafts, with pan checks disabled.
- Full recipe generates steps, checks them against the recording and enables live photo checks. On supported Windows installs the local Qwen runner keeps Hindi directions in the cook’s transcribed words and selects checkpoints for review. Transcription errors can carry through. Repeated on-screen measurements are retained separately. If generation fails, spoken notes are shown when available. A clip without usable spoken directions may fail. See [current results](docs/sprint14-validation.md) and the [test procedure](docs/full-validation.md).

## Local development

From `web`, use Node.js 24 and run `npm ci` if dependencies are missing. Run `npm run typecheck`, `npm test` and `npm run build` to check the frontend.

For a Windows shortcut, use `.\local.ps1` in the repo root and `npm.cmd run dev` inside `web` in a second terminal. Open http://127.0.0.1:5173/upload. The launcher also accepts Python arguments, for example `.\local.ps1 -m unittest test_draft`.

This development server only loads agents/local_pipeline.py for inference. It never selects the Bedrock adapter, even if VIRASAT_ALLOW_CLOUD is set. This does not control Kiro subscriptions or other AWS resources.
From the repository root with Python 3.12 run `python -m unittest -v` and `python server.py`. On Windows you can use `.\.venv\Scripts\python.exe`.

The local API is for a single developer on loopback. Keep the server private. See contracts/ for sample responses.

## Evidence checks
The API checks for nonempty evidence and matches quoted speech to timestamped segments or visual citations to frame timestamps. These checks do not establish that a visual interpretation or cooking instruction is correct. The cook should verify ambiguous steps.

## Benchmark fixtures

The walkthrough uses prepared notes from a licensed 75-second recording. The homepage and cookbook never request the video. The local and static builds include a captioned MP4 playback copy in `web/static`.

Run `node web/prepare-clip.mjs` from the repository root before Python checks that need the original WebM excerpt. This verifies the checksum and assembles six parts for local tests. See [media validation and credits](docs/media-validation.md).

## Verify the evidence

For Hindi, Hinglish and English text, run `python -m unittest media.tests.test_directions test_draft`. The parser scored 24/25 on the final synthetic set before tuning. After fixing the order of actions in “gud daalne se pehle aanch band kar dena”, it passes all 153 sentence cases and 18 grouping cases. These tests start with text. The earlier [four-video Hindi benchmark](docs/hindi-benchmark.md) measures word errors on selected audio windows. [Test history](docs/dev-log/media/SPRINT2.md)

Run `python evaluate.py` with Python 3.12. This replays four saved transcripts in seconds without installing models, contacting a service or using credentials. [Benchmark method and results](evaluation/README.md) · [Machine-readable extraction run](evaluation/decode.json) · [Recorded pasta notes](contracts/pasta.json) · [Hindi recording benchmark](docs/performance.md)
