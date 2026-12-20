# Virasat · विरासत · Andaaz Se

When Dadi says “thoda sa” over a pot of gajar ka halwa, the spoon tells part of the story. On your first winter away from home, finding that gesture in a long recording is hard with one hand on the pan. Virasat turns narrated cooking videos into recipe steps you can replay, correct and keep.

[Watch the demo on YouTube (2:54)](https://youtu.be/KZwVDPrAPpI) · [Open Winter Kitchen](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/) · [Try the interactive walkthrough](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/?view=walkthrough) · [Reproduce the AWS Strands call](demo-runbook.md#show-aws-strands-running-locally)

## What the camera adds

Which ingredient went in? In [step 8 of the reviewed halwa example](../contracts/winter.json), the screen shows ½ cup of sugar at 119.33 seconds. A pour follows at 121.45 seconds, then a cardamom label at 124.25 seconds. The Hindi summary links to 128.8 seconds. Pairing the pour with the nearest label alone could identify the wrong ingredient.

Virasat gives the speech, labels and gesture their own timestamps. When a measurement or stopping point needs confirmation, **Dadi’s Andaaza** prompts the cook to ask the family. Their answer stays beside the original evidence. The browser saves text and timestamps only.

## Where AWS fits

[Jump to the local Strands run at 1:46](https://youtu.be/KZwVDPrAPpI?t=106)

We used the [AWS open-source Strands Agents SDK](demo-runbook.md#show-aws-strands-running-locally) with local Qwen3-VL 2B. Three calls examined a frame, drafted a recipe and verified its evidence. A fourth reviewed a photo and withheld a recommendation. We verified all four calls in the execution log.

This was a separate local run. The [default engine](../agents/local_compact.py) can call the model directly. Both routes ran without paid cloud inference.

## Try the winter kitchen

Choose **See how it works** on the homepage. In the captioned pasta lesson, listen for the two flours at 0:30. Then compare “Combine them” at 68.43 seconds with the stirring frame at 68.50 seconds. Add a note about the two cups of each flour, save it and search for “cups” in **My cookbook**.

The [public walkthrough](public-qa.md) uses prepared evidence. [Run Virasat locally](../README.md#running-the-real-pipeline-locally) to analyze a new recording in Hindi, Hinglish or English and check a photo against a recipe step.

## What we measured

- **[Recipe generation](recipe-validation.md).** Four Hindi videos and one English excerpt produced 59 steps, including a previously missed instruction about butter and heat. All 59 speech citations kept their words and timestamps after reopening. The cook still needs to review the recipe for completeness.
- **[Hindi speech](recipe-validation.md).** We counted 37 word errors in 233 reference words (15.9%), unchanged from the previous benchmark. This covers eight development excerpts across four recordings. Full-video accuracy remains unmeasured.
- **[Paneer butter masala](paneer-quality.md).** Virasat retained all nine reviewed screen readings, including two oil additions, a cashew range and optional honey. The spoken excerpts had 15 errors in 42 words.
- **[Cooking Rescue](recipe-validation.md).** The checker withheld a recommendation in all five automatic checks. In four separate tests with manually chosen cues, it recognized foamy tea and golden oil and withheld advice on two unrelated dough photos. A single image cannot establish food safety.

## Credits

We used Kiro and OpenAI ChatGPT/Codex for planning, implementation, testing, debugging and documentation. Gemini assisted with review. Our original code is [MIT licensed](../LICENSE). The walkthrough uses the first 75 seconds of [*Cooking with Laura Homemade Pasta*](https://commons.wikimedia.org/wiki/File:Cooking_with_Laura_Homemade_Pasta.webm) by Northampton Community Television, trimmed, transcoded, transcribed and captioned under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). [Media credits](media-validation.md) · [Local demo runbook](demo-runbook.md)
