# Local recipe walkthrough

Use an original or explicitly licensed narrated video. Confirm permission for any footage, speech, text and names shown in the recording. Keep private test clips and their transcripts out of the presentation.

1. [Start the local app](../README.md#running-the-real-pipeline-locally) with the required models installed. Use a fresh browser profile. Check the upload works before presenting.
2. Choose **Create recipe**, select the video and set its language and mode. Show actual processing. If you cut a wait in the recording, label the cut.
3. Replay a step. Compare what the cook said with any separate screen readings and model observations. A frame cannot establish quantity or doneness.
4. If Dadi’s Andaaza flags a gap, ask the cook and enter the answer. Leave unresolved questions open.
5. Edit the recipe title, save and reopen it from **My cookbook**. Show the original evidence and family changes separately. Explain that the browser stores text and excludes the video and photos.

## Show AWS Strands running locally

For a live Full recipe and photo check on Windows with the verified Qwen3-VL
bundle, use the following from a fresh shell with the local dependencies and
Whisper Tiny installed. The diagnostic selects the engine for that process only.

```powershell
node web/prepare-clip.mjs
.\local.ps1 -m agents.s11_strands_check --compact
```

Look for four successful `LIVE` roles on `strands-compact-agent` and a zero
exit code. Use `--photo <path-to-jpeg>` to supply a specific comparison photo.
An uncertain decision means the cook still needs to check the cue.
The `--offline` option exercises mocked replies. Keep it out of the live demo.
See the [validation report](sprint11-validation.md) for scope and timings.

### Earlier SDK stream demonstration

Use a fresh PowerShell window at the repository root. Install the [local dependencies](../README.md#running-the-real-pipeline-locally) in `.venv`, have Ollama serving `qwen3-vl:2b` locally and check that the Whisper Tiny weights are installed. Run this separately from the web app.

The default fast motion adapter can call Ollama directly. Setting `VIRASAT_OLLAMA_THINK` to `omit` selects the SDK path for this model. Brief mode checks a selected cooking moment. The trace below prints the first actual SDK stream call during [show_strands.py](../show_strands.py). It leaves the inference code and saved walkthrough unchanged.

```powershell
node web/prepare-clip.mjs
$env:VIRASAT_OLLAMA_THINK='omit'
$env:VIRASAT_BRIEF='1'
$env:HF_HUB_OFFLINE='1'
$env:VIRASAT_ALLOW_CLOUD='0'
$env:OLLAMA_NO_CLOUD='1'
$env:VIRASAT_WHISPER_MODEL=(Resolve-Path 'media/models/faster-whisper-tiny').Path

$trace = @'
import runpy, sys, threading
seen = set()
def trace(frame, event, arg):
    if event != 'call':
        return
    name = (frame.f_globals.get('__name__') or '') + '.' + frame.f_code.co_qualname
    if name == 'strands.models.ollama.OllamaModel.stream' and name not in seen:
        seen.add(name)
        print('SDK call observed', name, flush=True)
sys.setprofile(trace)
threading.setprofile(trace)
try:
    runpy.run_path('show_strands.py', run_name='__main__')
finally:
    sys.setprofile(None)
    threading.setprofile(None)
'@
.\local.ps1 -c $trace
```

**What to capture.** Keep the SDK call, successful observation and matching timestamps together on screen. A verified run with Strands Agents SDK 1.70.0 and local Qwen3-VL 2B produced four notes and this match.

```text
SDK call observed strands.models.ollama.OllamaModel.stream
Model call role=observe outcome=ok elapsed=6.2s
4 notes | 20.64 seconds | matched
speech  68.43s  Combine them.
visual  68.50s  whisking
```

Timing and wording vary. If the trace line is absent, check the model and environment settings. An SDK version banner alone cannot establish the call. If the run reports no match, show the uncertainty or retry with the licensed clip. Close the demo shell when finished.

**Suggested narration.** “AWS’s open-source Strands Agents SDK sends a selected frame to Qwen running locally through Ollama. We can replay the whisking just after the cook says ‘Combine them.’ That helps us locate the action. The amount is still a question for the cook.”

## Recording plan

| Time | Show |
| --- | --- |
| 0:00–0:20 | Open [Winter Kitchen](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/). Ask how a first-time cook can follow a winter recipe when a relative says “thoda sa”. |
| 0:20–1:00 | Switch to the local app. Upload a licensed clip, label any time cut and replay a generated step. |
| 1:00–1:30 | Show the separate Strands run above, then replay the matching moment. |
| 1:30–2:10 | Compare speech and visual evidence. Show a local photo check and explain any uncertainty. |
| 2:10–2:35 | Add a family answer, save and reopen it. Show how the original evidence stays visible. |
| 2:35–2:45 | End with the [interactive walkthrough](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/?view=walkthrough) and credits. |

The public walkthrough uses saved evidence. Uploads and photo checks run locally. Credit [Cooking with Laura Homemade Pasta](https://commons.wikimedia.org/wiki/File:Cooking_with_Laura_Homemade_Pasta.webm) by Northampton Community Television, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/), first 75 seconds remuxed. List any further edits and [other media credits](media-validation.md).

Keep the final video under three minutes. Upload it to YouTube as public or unlisted, check playback while signed out and add the verified URL to the README.
