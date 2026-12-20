# Virasat · विरासत · Andaaz Se

A grandmother making gajar ka halwa says “thoda sa” as she pours. A first-time cook needs to see the pour, hear what comes next and know which details to ask her about. Virasat turns a narrated cooking video into steps the family can replay, correct and keep.

[Open Winter Kitchen](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/) · [Try the interactive walkthrough](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/?view=walkthrough) · [Reproduce the AWS Strands call](demo-runbook.md#show-aws-strands-running-locally)

## What the camera adds

In our [reviewed halwa example](../contracts/winter.json), step 8 brings together three kinds of evidence. The screen shows ½ cup of sugar at 119.33 seconds. A frame at 121.45 seconds shows a pour. The cardamom label appears at 124.25 seconds, and the Hindi summary links to 128.8 seconds. Treating those moments as simultaneous could attach the wrong ingredient to the gesture.

Virasat keeps them separate. When a quantity or stopping point is unclear, **Dadi’s Andaaza** asks the family. Their answer stays beside the original evidence. The cookbook stores text in that browser and leaves out video and photos.

## Try the winter kitchen

The bilingual interface pairs a snowy kitchen window and a woven border with a quiet cook-along view. On the homepage, choose **See how it works**. The captioned walkthrough uses previously processed evidence from a licensed recording. Play Laura’s instruction at 0:30, compare “Combine them” at 68.43 seconds with the stirring observation at 68.50 seconds, then add an answer and reopen it in **My cookbook**.

The [public build](public-qa.md) demonstrates playback and editing. Search for “cups” in **My cookbook** to find a saved family answer. To analyze your own recording, [run Virasat locally](../README.md#running-the-real-pipeline-locally). Choose Hindi or Hinglish narration when appropriate. Review the extracted words, screen readings and visual observations before saving.

## What we measured

| Check | Result | Scope |
| --- | --- | --- |
| [Hindi speech recognition](recipe-validation.md) | 37 word errors across 233 reference words (15.9%), unchanged from the previous benchmark. | Eight development excerpts across four videos. Full-video accuracy has not been established. |
| [Paneer butter masala](paneer-quality.md) | All nine reviewed screen readings were retained, including the cashew range and optional honey. | The two oil additions count separately. The Hindi excerpts still had 15 errors in 42 words. |
| [Full recipe generation](recipe-validation.md) | Five local uploads produced 59 steps, including an additional paneer passage about butter and heat. All 59 speech citations matched the transcript and timestamp after saving and reopening. | Four Hindi videos and one 75-second English excerpt. Evidence fidelity alone cannot establish recipe completeness. |
| [Cooking Rescue](recipe-validation.md) | With manually chosen cues, the checker recognized foamy tea and golden oil and withheld advice on two unrelated dough photos. | All five automatically selected step checks returned “uncertain.” A single image cannot establish food safety. |

## Where AWS fits

We ran the [Strands Agents SDK 1.70.0 check](demo-runbook.md#show-aws-strands-running-locally) on the licensed pasta clip using local Qwen3-VL 2B. All four calls ran through Strands. Observation, composition and verification produced two steps in 30.58 seconds overall. Cooking Rescue returned uncertain in 13.56 seconds. This was a separate local execution from the five-recording benchmark. The [public walkthrough](public-qa.md) replays prepared evidence.

The [default local engine](../agents/local_compact.py) can generate recipes and review photos directly. The [Strands integration](../agents/s11_strands.py) is optional. Both routes ran without paid cloud inference.

## Credits

We used Kiro and OpenAI ChatGPT/Codex for planning, implementation, testing, debugging and documentation. Gemini assisted with review. Our original code is [MIT licensed](../LICENSE). The walkthrough uses the first 75 seconds of [*Cooking with Laura Homemade Pasta*](https://commons.wikimedia.org/wiki/File:Cooking_with_Laura_Homemade_Pasta.webm) by Northampton Community Television, trimmed, transcoded, transcribed and captioned under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). [Media credits](media-validation.md) · [Demo recording checklist](demo-runbook.md)
