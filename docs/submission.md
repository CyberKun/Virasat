# Virasat · Andaaz Se

[Try the winter demo](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/?view=winter). Open step 6 to ask about milk reduction, then compare the sugar caption and the detected pour in step 8. Save an answer to the family vault to keep your own version in this browser.

Winter in many Indian homes means gajar ka halwa. A family cook can say
“thoda sa” while measuring by hand, or decide the carrots are ready by
looking at the pan. A beginner reading a transcript misses those moments.

Virasat turns a narrated cooking video into timestamped notes. It preserves
spoken stopping cues, flags unclear quantities and lets a family member add
corrections and memories without changing the original evidence. A saved
copy stays in that browser. The vault saves text and excludes video and photos.

## Where AWS fits

The recorded pasta example used the open-source Strands Agents SDK
with Ollama and local Qwen3-VL 2B. The current default quick and detailed
motion checks use a dedicated adapter that talks directly to local Ollama or a
[temporary Windows runner](performance.md). The saved demo runs without model calls. Our code checks
whether the action matches the narration before attaching visual evidence.
If vision fails, the app can still return speech notes. No AWS cloud endpoint
is required for this path.

## Evidence and limits

The [public demo](public-qa.md) runs from static files. It shows reviewed results.
Analysing a new video requires the local Python service and installed models.

The licensed pasta excerpt produced four notes and one matched action.
The illustrated pan check uses scripted answers. A separate [Hindi recording](https://www.youtube.com/watch?v=Itmgm80jDJA)
by Kabita’s Kitchen produced 14 notes, seven measurements, eleven cooking captions,
two matched pours and ten questions. The public snapshot uses Hindi summaries,
reviewed English notes and links back to the creator. It excludes the original
footage and transcript. Word accuracy has not been measured. Live pan assessment
and complete recipe generation remain experimental.

## What to check in the demo

At step 8 the frame at 2:01 shows a pour. The reviewed Hindi summary links
to 2:08. These are separate evidence points. The pour alone cannot establish
the ingredient or quantity. Use the on-screen measurement link to check the label.

Dadi’s Andaaza uses rules to ask for missing detail. It cannot recover a family
measurement from a gesture. On the development laptop, a 252.68-second Hindi
clip took [255.05 seconds](performance.md) to analyse. The public reader opens
the reviewed result immediately.

[Recording plan and credit checklist](demo-runbook.md)

## Tools and credits

We used Kiro and OpenAI ChatGPT/Codex for planning, implementation, testing,
debugging, integration and documentation. Gemini assisted with review. Our original code is [MIT licensed](../LICENSE). Runtime models are Whisper and
Qwen3-VL. See [media credits](media-validation.md) for the source footage
and licences. The bundled pasta video is a 75-second excerpt of Northampton
Community Television's *Cooking with Laura Homemade Pasta*, trimmed and
transcribed under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/).
