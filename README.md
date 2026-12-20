<a href="https://virasat-winter-kitchen.aditya-2896.chatgpt.site/?view=walkthrough">
  <img src="docs/winter-kitchen.svg" width="100%" alt="Virasat · विरासत — Family recipes, kept. Winter Hacks · Andaaz Se">
</a>

<p align="center">
  <strong><a href="https://virasat-winter-kitchen.aditya-2896.chatgpt.site/?view=walkthrough">Try the interactive walkthrough</a></strong> ·
  <a href="https://virasat-winter-kitchen.aditya-2896.chatgpt.site/">Winter Kitchen</a> ·
  <a href="docs/submission.md">Submission</a> ·
  <a href="#running-the-real-pipeline-locally">Run locally</a>
</p>

# Virasat · विरासत

**Turn a family cooking video into a recipe you can replay, correct and keep.** Virasat pairs spoken instructions with video frames and on-screen measurements. It supports Hindi, Hinglish and English narration.

Dadi says *“thoda sa”* as she tips a spoon over a pot of gajar ka halwa. Your first winter away from home, you remember her words. How full was the spoon?

In our [reviewed halwa example](docs/submission.md#what-the-camera-adds), a sugar label appears at **119.33 s**, a pour at **121.45 s** and a cardamom label at **124.25 s**. The cook explains it later. Virasat keeps those moments separate. When the amount is unclear, **Dadi’s Andaaza** asks the family. Their answer stays beside the original evidence.

## Try it in one minute

[Open Laura’s pasta lesson](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/?view=walkthrough) in your browser. No account, upload or installation required.

1. **Listen** at 0:30. Laura names two flours. Remember them.
2. Choose **Watch the action**. The words “Combine them” at 68.43 seconds lead to a stirring frame just 70 milliseconds later.
3. Choose **Add your note**. Replay “two cups of each” at 0:45, write down the two flours and save. Find the answer again by searching for “cups” in **My cookbook**.

[![Play the walkthrough showing Laura stirring beside the timestamped instruction](docs/screenshots/walkthrough.png)](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/?view=walkthrough)

| Where | What you can do |
| --- | --- |
| [Public Winter Kitchen](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/) | Replay prepared notes from the licensed clip, add family answers and search saved recipes. |
| [Local app](#running-the-real-pipeline-locally) | Analyze your own recordings, generate a Full recipe and check a photo against a cooking cue. |

Each cookbook stores text and timestamps in that browser for that site. Video and photos stay out of saved copies. Anyone using the same browser profile can read the unencrypted text. Clearing site data removes it.

## Where AWS fits

We ran the **AWS open-source Strands Agents SDK** with **Qwen3-VL 2B** on a Windows laptop. Three calls turned the licensed clip into two recipe steps. A fourth checked a photo and returned *uncertain*. All four calls used the local Strands engine.

| Observe | Compose | Verify | Rescue |
| --- | --- | --- | --- |
| Examine a frame | Draft the steps | Check the evidence | Review a photo |
| 6.30 s | 2.98 s | 3.64 s | 7.33 s |

These are individual model calls from a [recorded SDK run](docs/demo-runbook.md#show-aws-strands-running-locally). Full generation took 30.58 seconds overall. The photo check took 13.56 seconds. The default app uses `auto` and can call the local model directly. Neither path requires paid cloud inference.

## Sprint 14 results

The [five-recording comparison](docs/sprint14-validation.md) used the default local engine. It covered pasta, paneer, chai, dal and paratha.

| What we checked | What happened |
| --- | --- |
| Full recipe generation | **5/5 completed** with 59 steps, including a previously missed paneer instruction about butter and heat. |
| Save and reopen | **59/59 speech citations** kept their words and timestamps. A complete recipe still needs the cook’s review. |
| Hindi speech | **15.9% word error rate** on eight development excerpts (37 errors in 233 words). Full-video accuracy remains unmeasured. |
| On-screen quantities | **9/9** reviewed paneer readings matched the reference. |
| Photo guidance | All five automatically selected checks returned **uncertain**. Four separate controls with fixed cues matched expectations. A photo cannot establish food safety. |

[Benchmark methods and memory use](docs/sprint14-validation.md) · [Sprint 13 baseline](docs/sprint13-validation.md) · [27 public browser checks](docs/public-qa.md)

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

The [media pipeline](media/pipeline.py) timestamps speech with Whisper or Hindi IndicConformer. Tesseract reads English labels. The [recipe engine](agents/engine.py) checks quoted words and frame references before showing steps. A matching timestamp helps a cook replay a claim and decide whether it is right.

<details>
<summary>View the processing diagram and optional integrations</summary>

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

Keep both terminals open and visit [Create recipe](http://127.0.0.1:5173/upload). Keep the development server on loopback. For a first test, select `web/public/laura-pasta-75.webm`, the licensed excerpt assembled during setup.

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
