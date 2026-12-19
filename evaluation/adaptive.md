# Detailed notes on local hardware

Choose **Upload → Other options → Detailed notes**. The local API accepts
`X-Virasat-Mode: detailed`. The static demo uses the saved recording, so it
does not run these checks.

## What was timed

Single runs on 19 December 2026, using the 75-second pasta excerpt, Strands
Agents 1.70.0 and Ollama Qwen3-VL 2B (Q4_K_M, CPU). The observer saw one
JPEG per call, at most 280 × 180 pixels, with a 4,096-token context and a
64-token output limit. Timing depends on model residency, cache and CPU load.

| Run | Elapsed | Observed result |
| --- | ---: | --- |
| Original quick pipeline, model initially unloaded | 66.89 s | 58.5 s in vision, four notes, one match |
| Three fixed frames, model already loaded | 179.49 s | Vision calls only, one usable description |
| Detailed pipeline, model already loaded | 18.38 s | 9.4 s in vision, four notes, one match |

The detailed run checked only the one eligible step. It reproduced the
68.43 s speech and 68.50 s stirring match. The timings cannot establish a
speedup. The original recording does not test three independent narrated actions.

For the fixed-frame probe the first two calls (22.56 s and 56.06 s) returned
validation errors after 63.59 s and 57.45 s. The third (68.50 s) returned
a limited-quality observation after 58.44 s. These frames were chosen for
timing only. They do not represent three instructions.

A separate integration check supplied synthetic speech labels at 22.53,
56.03 and 68.50 seconds alongside cached pasta frames. The real observer
returned two invalid responses (60.9 and 72.9 seconds). With about 76 seconds
left, the estimated next call plus margin exceeded the remaining allowance.
The pipeline stopped after 134.06 seconds and retained all three speech
notes without adding visual evidence. This checks the time limit, not
recognition accuracy. Automated tests cover three accepted matches using
scripted responses. Real footage with three verified matches remains untested.

## Reproduce locally

Prepare the clip and install the local dependencies and model as described
in the README. The end-to-end runs used local faster-whisper-tiny weights.
On Windows, run these commands from the repository root.

```powershell
node web/prepare-clip.mjs
$env:HF_HUB_OFFLINE = "1"
$env:VIRASAT_WHISPER_MODEL = (Resolve-Path media/models/faster-whisper-tiny).Path
.\local.ps1 show_strands.py
.\local.ps1 benchmark_vision.py
.\local.ps1 show_strands.py --detailed
.\local.ps1 -m unittest test_adaptive
```

## Limits and evidence

- Speech-only uses zero vision calls. Quick and full recipe modes retain their
  one-frame limits. Detailed mode attempts at most three sequential observations.
- The existing media budget and `VIRASAT_OLLAMA_MAX_FRAMES` can reduce the
  number of candidates. Zero disables visual checks for notes.
- Only frames inside a linked speech segment qualify. Skip negated instructions
  and ambiguous step links. Prioritize different action types, then different
  steps showing the same action. Never use two frames for one step.
- Detailed vision has a 210-second allowance after extraction. Each observation
  has a 90-second limit. A lower `VIRASAT_OLLAMA_DEADLINE` reduces the shared
  allowance. Start another check only if the remaining time covers the slowest
  completed attempt plus 5%. Setup, decoding and model preflight can add time.
- Reject late, uncertain, conflicting or unusable observations. A malformed
  answer consumes time but does not block later candidates. A service failure
  stops further attempts. Earlier matches and the speech draft remain available.
- Matching is a text heuristic. The number shown in the reader counts steps
  with accepted visual evidence, not calls. It does not establish ingredient
  identity, amount, doneness or the accuracy of the whole recipe.
