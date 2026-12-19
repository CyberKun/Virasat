# Virasat · Andaaz Se

A home cook might say “thoda sa” while measuring by hand. A transcript alone can leave a beginner wondering how much to use. [Run Virasat locally](../README.md#running-the-real-pipeline-locally) to try a recording you have permission to use.

Virasat turns a narrated cooking video into timestamped notes. It preserves
spoken stopping cues, flags unclear quantities and lets a family member add
corrections and memories without changing the original evidence. A saved
copy stays in that browser. The cookbook saves text and excludes video and photos.

## Where AWS fits

The historical pasta benchmark used the open-source Strands Agents SDK
with Ollama and local Qwen3-VL 2B. The current default quick and detailed
motion checks use a dedicated adapter that talks directly to local Ollama or a
[temporary Windows runner](performance.md). Our code checks
whether the action matches the narration before attaching visual evidence.
If vision fails, the app can still return speech notes. No AWS cloud endpoint
is required for this path.

## Evidence and limits

The [static build](public-qa.md) provides setup guidance and a browser-local cookbook. Analysing a new video requires the local Python service and installed models. The [Hindi benchmark](hindi-benchmark.md) measures word errors on selected passages from four recordings. Live pan assessment and complete recipe generation remain experimental.

## What to check in the demo

Upload a narrated clip locally. Compare a step with its timestamp, then review any on-screen amount or visual observation separately. A detected action cannot establish an ingredient, quantity or doneness. Dadi’s Andaaza uses rules to ask for missing details. Save a correction and reopen the recipe to show how the original evidence stays intact.

[Recording plan and credit checklist](demo-runbook.md) · [Historical performance measurements](performance.md)

## Tools and credits

We used Kiro and OpenAI ChatGPT/Codex for planning, implementation, testing,
debugging, integration and documentation. Gemini assisted with review. Our original code is [MIT licensed](../LICENSE). The local pipeline supports Whisper, Hindi IndicConformer and Qwen3-VL. See [media credits](media-validation.md) for the source footage
and licences. The pasta benchmark fixture is a 75-second excerpt of Northampton
Community Television's *Cooking with Laura Homemade Pasta*, trimmed and
transcribed under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/).
