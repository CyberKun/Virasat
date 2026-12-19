# Virasat · विरासत · Andaaz Se

A grandmother making gajar ka halwa says “thoda sa” as she pours. A first-time cook needs to see the pour, hear what comes next and know which details to ask her about. Virasat turns a narrated cooking video into steps the family can replay, correct and keep.

[Open Winter Kitchen](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/) · [Try the interactive walkthrough](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/?view=walkthrough) · [Reproduce the AWS Strands call](demo-runbook.md#show-aws-strands-running-locally)

## What the camera adds

In our [reviewed halwa example](../contracts/winter.json), step 8 brings together three kinds of evidence. The screen shows ½ cup of sugar at 119.33 seconds. A frame at 121.45 seconds shows a pour. The cardamom label appears at 124.25 seconds, and the Hindi summary links to 128.8 seconds. Treating those moments as simultaneous could attach the wrong ingredient to the gesture.

Virasat keeps them separate. When a quantity or stopping point is unclear, **Dadi’s Andaaza** asks the family. Their answer stays beside the original evidence. The cookbook stores text in that browser and leaves out video and photos.

## Try the winter kitchen

The bilingual interface pairs a snowy kitchen window and a woven border with a quiet cook-along view. On the homepage, choose **See how it works**. The captioned walkthrough uses previously processed evidence from a licensed recording. Play Laura’s instruction at 0:30, compare “Combine them” at 68.43 seconds with the stirring observation at 68.50 seconds, then add an answer and reopen it in **My cookbook**.

The [public build](public-qa.md) demonstrates playback and editing. To analyze your own recording, [run Virasat locally](../README.md#running-the-real-pipeline-locally). Choose Hindi or Hinglish narration when appropriate. Review the extracted words, screen readings and visual observations before saving.

## What we measured

| Check | Result | Scope |
| --- | --- | --- |
| [Hindi speech recognition](hindi-benchmark.md) | Switching from Whisper Small to IndicConformer reduced word error from 69.5% to 18.5%. | Eight development excerpts, 233 reference words across four videos. |
| [Paneer butter masala](paneer-quality.md) | Retrying low-confidence speech reduced errors from 21 to 15 on 42 paneer words. Improved caption reading recovered nine measurement events, up from four. | We visually checked all nine events. Two appearances of the oil label count separately. The separate midpoint speech check showed no further gain from retrying. |
| [Full recipe generation](full-validation.md) | Four local uploads produced 55 steps across paratha, paneer, masala chai and dal. All four saved copies retained their evidence after reload. | Generation took 114–170 seconds per video on our test machine. These checks establish completion and persistence. |
| [Live photo checks](full-validation.md#photo-controls-after-the-first-pass) | The checker recognized foamy tea and golden oil with manually supplied cues and withheld advice for mismatched dough photos. | Both subsequent winter-interface tests against generated steps returned “uncertain.” A photo cannot establish doneness reliably. |

## Where AWS fits

The [recorded pasta benchmark](media-validation.md) used the AWS open-source Strands Agents SDK with Ollama and local Qwen3-VL 2B. The [note builder](../agents/draft.py) selects frames and calls the [Strands provider](../agents/strands_provider.py). For the default local motion check, a [dedicated adapter](../agents/ollama_local.py) sends the image to Ollama or a temporary Windows runner. The [compact Windows path](../agents/local_compact.py) can also generate full recipes and check photos directly. These runs required no paid cloud inference. See [performance and limitations](performance.md).

## Credits

We used Kiro and OpenAI ChatGPT/Codex for planning, implementation, testing, debugging and documentation. Gemini assisted with review. Our original code is [MIT licensed](../LICENSE). The walkthrough uses the first 75 seconds of [*Cooking with Laura Homemade Pasta*](https://commons.wikimedia.org/wiki/File:Cooking_with_Laura_Homemade_Pasta.webm) by Northampton Community Television, trimmed, transcoded, transcribed and captioned under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). [Media credits](media-validation.md) · [Demo recording checklist](demo-runbook.md)
