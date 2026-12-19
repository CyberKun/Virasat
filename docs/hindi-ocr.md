# Hindi narration and on-screen measurements

In the local upload screen, select **Hindi or Hinglish narration** for Hindi-led speech. Choose **Cooking notes** or **Detailed notes** to also read English ingredient captions. Replay each amount from its timestamp before using it. Separate additions of the same ingredient stay separate.

## Local setup

Use the [local pipeline setup](../README.md#running-the-real-pipeline-locally) with multilingual faster-whisper Small. The Hindi checkbox uses `VIRASAT_HINDI_MODEL`, then `media/models/hindi-small` if present, then the regular Whisper model. To download Small on a fresh checkout, run `python -m media.setup_model --yes --size small` once and point `VIRASAT_HINDI_MODEL` at the resulting `media/models/faster-whisper-small` directory. Inference only loads local weights.

Install Tesseract with English data. Check that `tesseract --list-langs` includes `eng`. On Windows the backend also checks the default Tesseract-OCR directory under Program Files. If OCR is unavailable, spoken notes still work.

To reproduce a detailed run from the repository root, start local Ollama with the configured vision model installed. Set `VIRASAT_REAL_VIDEO` to the local file path and run this in the project Python environment.

```python
import json, os, tempfile
from pathlib import Path
import core

with tempfile.TemporaryDirectory() as folder:
    recipe = core.analyze(Path(os.environ["VIRASAT_REAL_VIDEO"]), Path(folder),
                          mode="detailed", hindi=True)
    print(json.dumps(recipe.get("measurements", []), ensure_ascii=False, indent=2))
```

## Interpreting the result

The upload sends `X-Virasat-Language: hi` when selected. Hindi decoding splits near quiet breaks, typically every 8–12 seconds, and retries suspicious text without a vocabulary prompt. Replay starts at the decoding window, so a spoken instruction may begin several seconds later. Review numbers and names by ear.

OCR looks for light English text on a dark background in the bottom fifth of the picture. Two frames within two seconds must agree on ingredient, amount and unit. Brief captions, Devanagari labels and other layouts can be missed. Repeated recognition errors are possible. Labels stay separate from speech and action checks. They accompany a draft when spoken steps are available.

## Hindi steps and visual checks

Long Hindi passages get short rule-based summaries for recognized cooking phrases. Ambiguous passages can show a listening prompt. Original speech quotes stay in the evidence drawer. The words “स्क्रीन पर” introduce nearby caption amounts, which may describe a different part of the same speech window. Check the original English labels and timestamps in the measurements list.

In Cooking notes and Detailed notes, repeated labels guide frame timing. The selector looks for movement roughly two seconds after a label appears and prioritizes different spoken passages. The observer crops the bottom fifth and receives no speech, expected action or OCR text. With the default local Qwen3-VL 2B model and thinking disabled, the brief observer uses the local Ollama generation endpoint with a fixed set of motion labels through the provider's deadline and validation checks. Other models use the existing chat path.

Only an action compatible with the original narrated step can be attached. A pour can support an addition during a repeated ingredient caption. An image match cannot establish the ingredient, amount, temperature or doneness. A single still can be misclassified. Replay before relying on it. Run `python -m unittest test_motion_notes test_adaptive test_hindi_ocr` for offline regression checks.

## Cooking directions and Dadi’s Andaaza

Cooking notes and Detailed notes also look for short English captions about cooking times, mixing, selected ingredient additions and switching off the heat. Two distinct samples within two seconds must agree. Each caption is linked to the step whose speech window contains it, or a unique upcoming step within two seconds. Unassigned captions stay out of the recipe. A timer describes the source video and cannot establish doneness.

With Hindi narration selected, recognized phrases can prompt a question about texture, heat, timing or amount. A missed carrot-roasting passage can become a separate step when it also mentions softness. Exact spoken stopping cues take priority. These rules cover a limited vocabulary and may miss phrasing or misinterpret noisy speech.

Use the caption timestamp to check the on-screen text and the replay button under Dadi’s Andaaza to hear the relevant speech. Write the cook’s answer in the field or choose **Ask Dadi later**. Review and save the family copy to retain the answer separately from the original evidence. Saved copies retain text and timestamps only.

### Beyond the winter recipe

The local speech, quick and detailed modes also ask about missing information in other dishes. The prompts use the cited speech and link to a speech timestamp. They never fill in a family answer.

| Spoken example | What the reader asks about |
| --- | --- |
| थोड़ा नमक डालें। | Amount of salt |
| thoda paani daalo | Amount of water, in Roman Hindi |
| तेल गरम करें। | Heat level |
| थोड़ी देर पकाएं। | Cooking time |
| Reduce the sauce. | What to look for before continuing |
| Add two cups of rice and one spoon. | Which ingredient the second measure belongs to |

These examples are transcript tests. The winter recipe remains the only Hindi video benchmark. The rules use a limited vocabulary, can miss compound ingredients and may decline a valid paraphrase. Carrot-specific recovery remains a separate heuristic. In generated recipes the amount guard compares recognized quantities and units with their cited speech, including simple ingredient names when available. It cannot establish that a transcription was correct.

Run `python -m unittest test_completeness` from the project root and `npm test -- src/test/andaaza.test.tsx` from `web` for focused checks.
