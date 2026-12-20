<a href="https://virasat-winter-kitchen.aditya-2896.chatgpt.site/?view=walkthrough">
  <img src="docs/winter-kitchen.svg" width="100%" alt="Virasat · विरासत — Family recipes, kept. Winter Hacks · Andaaz Se">
</a>

<p align="center">
  <strong><a href="https://youtu.be/KZwVDPrAPpI">Watch the demo on YouTube (2:54)</a></strong> ·
  <strong><a href="https://virasat-winter-kitchen.aditya-2896.chatgpt.site/?view=walkthrough">Try the interactive walkthrough</a></strong> ·
  <a href="https://virasat-winter-kitchen.aditya-2896.chatgpt.site/">Winter Kitchen</a> ·
  <a href="docs/submission.md">Submission</a> ·
  <a href="#running-the-real-pipeline-locally">Run locally</a>
</p>

# Virasat · विरासत

**Turn a family cooking video into a recipe you can replay, correct and keep.** Virasat pairs spoken instructions with video frames and on-screen measurements. It supports Hindi, Hinglish and English narration.

It’s your first winter away from home. You’re making gajar ka halwa, and you remember Dadi saying *“thoda sa”* as she tipped the spoon. How full was it?

In our [reviewed halwa example](docs/submission.md#what-the-camera-adds), a sugar label appears at **119.33 s**, a pour at **121.45 s** and a cardamom label at **124.25 s**. Which ingredient went in? Virasat lets you check each moment separately. If the recording leaves a question open, **Dadi’s Andaaza** gives you a place to keep the family’s answer beside the original evidence.

## Try it in one minute

[Open Laura’s pasta lesson](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/?view=walkthrough) in your browser. No account, upload or installation required.

1. **Listen** at 0:30. Which two flours does Laura name?
2. Choose **Watch the action**. Laura says “Combine them” at 68.43 seconds. The frame at 68.50 seconds shows her stirring, just 70 milliseconds later.
3. Choose **Add your note** and replay “two cups of each” at 0:45. Enter “2 cups all-purpose flour + 2 cups pasta flour” and save. Search for “cups” in **My cookbook** to find your answer.

[![Play the walkthrough showing Laura stirring beside the timestamped instruction](docs/screenshots/walkthrough.png)](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/?view=walkthrough)

| Where | What you can do |
| --- | --- |
| [Public Winter Kitchen](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/) | Replay prepared notes from the licensed clip, add family answers and search saved recipes. |
| [Local app](#running-the-real-pipeline-locally) | Analyze your own recordings, generate a Full recipe and check a photo against a cooking cue. |

**Your cookbook stays in this browser.** Saved copies contain text and timestamps only. The public site and local app keep separate cookbooks. Anyone using the same browser profile can read the unencrypted text. Clearing site data removes it.

## Where AWS fits

[Jump to the local Strands run at 1:46](https://youtu.be/KZwVDPrAPpI?t=106)

We used the **AWS open-source Strands Agents SDK** with **Qwen3-VL 2B** on a Windows laptop. Three calls turned the licensed clip into two recipe steps. A fourth reviewed a photo and found too little evidence to recommend moving on.

| Observe | Compose | Verify | Rescue |
| --- | --- | --- | --- |
| Examine a frame | Draft the steps | Check the evidence | Review a photo |
| 6.30 s | 2.98 s | 3.64 s | 7.33 s |

All four calls ran through Strands in a [separate local test](docs/demo-runbook.md#show-aws-strands-running-locally). Including processing outside the model, recipe generation took 30.58 seconds and the photo check took 13.56 seconds. The default app uses `auto` and can call the local model directly. Both paths work without paid cloud inference.

## Reliability and safeguards

- **Check a step.** Replay the cook’s words and inspect the cited frame. A timestamp helps you find the source. The cook still needs to check the interpretation.
- **Confirm a quantity.** A pour can show when an ingredient went in. If the recording leaves the amount open, ask the cook and save their answer.
- **Review a photo.** If Cooking Rescue displays “Can’t tell from this photo,” retake it or replay the cook’s demonstration. A single photo cannot establish doneness or food safety.

## Validation results

The [five-recording comparison](docs/recipe-validation.md) used the default local engine. It covered pasta, paneer, chai, dal and paratha.

| What we checked | What happened |
| --- | --- |
| Full recipe generation | **5/5 completed** with 59 steps, including a previously missed paneer instruction about butter and heat. |
| Save and reopen | **59/59 speech citations** kept their words and timestamps. A complete recipe still needs the cook’s review. |
| Hindi speech | **15.9% word error rate** on eight development excerpts (37 errors in 233 words). Full-video accuracy remains unmeasured. |
| On-screen quantities | **9/9** reviewed paneer readings matched the reference. |
| Photo guidance | Cooking Rescue withheld a recommendation in all five automatic checks. All four [separate controls](docs/full-validation.md#photo-controls-after-the-first-pass) with manually chosen cues matched expectations. |

[Benchmark methods and memory use](docs/recipe-validation.md) · [Baseline results](docs/baseline-validation.md) · [27 public browser checks](docs/public-qa.md)

## Create your first recipe

On your local computer, open **Create recipe** and select an MP4, MOV or WebM up to five minutes and 200 MB. For Hindi-led speech, select **Hindi or Hinglish narration**. Start with **Cooking notes** for a quick review or choose **Other options → Full recipe** for photo checks.

<table>
  <tr>
    <th width="33%">Local upload</th>
    <th width="33%">Public replay</th>
    <th width="33%">Public family note</th>
  </tr>
  <tr>
    <td align="center"><img src="docs/screenshots/create-mobile.png" width="260" alt="Choose a local video"></td>
    <td align="center"><img src="docs/screenshots/walkthrough-mobile.png" width="260" alt="Check the action"></td>
    <td align="center"><img src="docs/screenshots/answer-mobile.png" width="260" alt="Answer the quantity question"></td>
  </tr>
</table>

[Home screen](docs/screenshots/cookbook-home.png) · [Saved answer](docs/screenshots/saved-answer.png) · [Cookbook search](docs/screenshots/cookbook-search.png) · [Public site verification](docs/public-qa.md)

## How Virasat checks a cooking action

The [media pipeline](media/pipeline.py) timestamps speech with Whisper or Hindi IndicConformer. Tesseract reads English labels. Virasat uses spoken actions to select nearby frames for visual review. The [recipe engine](agents/engine.py) checks quoted words and frame references before showing steps.

<details>
<summary>View the processing diagram and optional integrations</summary>

[![Local recipe processing from video through speech, frames, Qwen and evidence checks to a saved family note](docs/recipe-flow.svg)](docs/recipe-flow.svg)

Cookbook search works in the browser. For local use, [OpenSearch](integrations/opensearch/README.md) and [Cedar](integrations/cedar/README.md) support permission-scoped search. The [SAM CLI harness](integrations/sam/README.md) checks job plans locally. The host runs the models.

</details>

## Running the real pipeline locally

For a first Windows setup, install Python 3.12, Node.js 24 and Ollama. Start Ollama and run these commands from the repository root in PowerShell. Initial downloads require internet access.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\local.ps1 -m media.setup_model --yes --size small
ollama pull qwen3-vl:2b
npm.cmd --prefix web ci
node web/prepare-clip.mjs
```

For Hindi and screen readings, also follow the [IndicConformer and Tesseract setup](docs/hindi-ocr.md). To reproduce the separate Strands run, use the [Whisper Tiny diagnostic](docs/demo-runbook.md#show-aws-strands-running-locally).

| Terminal | Command from the repository root |
| --- | --- |
| Python API | `.\local.ps1` |
| React app | `npm.cmd --prefix web run dev` |

With both terminals running, visit `http://127.0.0.1:5173/upload`. Keep the server on loopback. For a first test, select `web/public/laura-pasta-75.webm`, the licensed excerpt assembled during setup.

## Explore the repository

| Goal | Start here |
| --- | --- |
| Follow a request | [React UI](web/src) · [Python API](server.py) · [Analysis](core.py) · [Response examples](contracts) |
| Inspect the AI | [Speech and frames](media) · [Recipe and photo checks](agents) · [Strands engine](agents/s11_strands.py) |
| Reproduce the results | [Local development and tests](docs/development.md) · [Saved transcript evaluation](evaluation/README.md) · [Full browser test](docs/full-validation.md) |
| Review the submission | [Project write-up](docs/submission.md) · [Demo runbook](docs/demo-runbook.md) · [Documentation index](docs/README.md) · [Timeline](docs/timeline.md) |

## Evidence, tools and reuse

The walkthrough uses the first 75 seconds of [*Cooking with Laura Homemade Pasta*](https://commons.wikimedia.org/wiki/File:Cooking_with_Laura_Homemade_Pasta.webm) by Northampton Community Television, trimmed, transcoded and captioned under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). See [media credits](docs/media-validation.md).

We used Kiro and OpenAI ChatGPT/Codex for planning, implementation, testing and documentation. Gemini assisted with review. The [MIT license](LICENSE) covers original project code. Third-party media, fonts, models and dependencies retain their own terms.
