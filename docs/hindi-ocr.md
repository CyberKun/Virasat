# Hindi narration and on-screen measurements

In the local upload screen, select **Hindi or Hinglish narration** for Hindi-led speech. Choose **Cooking notes** or **Detailed notes** to also read English ingredient captions. Replay each amount from its timestamp before using it. Separate additions of the same ingredient stay separate.

## Local setup

Use the [local pipeline setup](../README.md#running-the-real-pipeline-locally). Install the Hindi speech model once from the project root with the project environment active.

```powershell
python -m media.setup_hindi --yes
```

This fetches about 261 MB of public model data into the ignored `media/models/indic-hi` directory. It checks the SHA-256 of the model and vocabulary. The app loads both locally, with CPU inference through ONNX Runtime. Uploads never trigger downloads. The setup uses the [pronoobie ONNX export](https://huggingface.co/pronoobie/indic_conformer_hi_float16_onnx_256_vocab) of [AI4Bharat IndicConformer](https://huggingface.co/ai4bharat/indicconformer_stt_hi_hybrid_rnnt_large). The pinned export lists an MIT license. The downloader fetches only model data and the ordered token table.

Hindi mode selects IndicConformer when installed. An explicit `VIRASAT_HINDI_MODEL` keeps your existing Whisper choice. Set `VIRASAT_HINDI_ENGINE=ctc` to require the verified ONNX files, or `VIRASAT_HINDI_ENGINE=whisper` to compare with the earlier recognizer. Without the new files the default still uses `media/models/hindi-small` or the regular Whisper model. To install multilingual Whisper Small, use `python -m media.setup_model --yes --size small` and set `VIRASAT_HINDI_MODEL` to the downloaded directory.

The recognizer keeps the original short speech windows and their time boundaries. For uncertain IndicConformer windows of at least four words it can retry once at 85% playback speed. It compares the model’s average nonblank log scores and checks for large length changes and broken Devanagari marks. These scores are heuristics. The recognizer can write English words phonetically in Devanagari and confuse similar sounds. Check ingredients, numbers, units and negatives against the recording.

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

In **Spoken notes only**, **Cooking notes** and **Detailed notes**, each clarification question links back to the cook’s words. Replay that moment, then ask the family for the detail you need. The answer stays blank until someone adds it.

| Spoken example | What the reader asks about |
| --- | --- |
| थोड़ा नमक डालें। | Amount of salt |
| thoda paani daalo | Amount of water, in Roman Hindi |
| तेल गरम करें। | Heat level |
| थोड़ी देर पकाएं। | Cooking time |
| Reduce the sauce. | What to look for before continuing |
| Add two cups of rice and one spoon. | Which ingredient the second measure belongs to |

These examples are transcript tests. See the [four-video benchmark](hindi-benchmark.md) for measurements on real recordings. The rules use a limited vocabulary, can miss compound ingredients and may decline a valid paraphrase. Carrot-specific recovery remains a separate heuristic. In generated recipes the amount guard compares recognized quantities and units with their cited speech, including simple ingredient names when available. It cannot establish that a transcription was correct.

When the first OCR pass yields no measurements, the local pipeline tries taller subtitle crops and checks the bottom line for counts such as “8–10 kaju”. It requires matching readings from two distinct frame times. Several crops of a single frame can never confirm a measurement. Ranges stay intact and counts remain separate from weight and volume.

When the frame budget permits, up to two slots can cover spoken actions missed by scene selection. The selector looks for motion across adjacent samples above the subtitle band. For a spoon measure of a named liquid, a frame up to 0.75 seconds before the caption may show a short pour. This requires the same liquid in the speech and both caption readings inside that speech window. A visual match still requires an independent model result on the cropped frame. It supports only the action and cannot establish the amount.

Run `python -m unittest test_indic test_hindi_ocr test_completeness` from the project root and `npm test -- src/test/andaaza.test.tsx` from `web` for focused checks.
