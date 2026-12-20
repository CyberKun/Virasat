# Hindi transcription on four cooking videos

For the latest five-recording results, see [Sprint 14 validation](sprint14-validation.md).

The [follow-up benchmark](paneer-quality.md) uses the combined results below as its baseline. It covers the adaptive speech retry, multi-line OCR and visual checks.

We compared the original Hindi Whisper Small pipeline at `2b8edca`, the same pipeline with IndicConformer, and a combined run that also changed step grouping, action vocabulary and OCR. All runs used Detailed notes on the original files. Processing was local on a Ryzen 5 5500U. No paid inference or cloud deployment was involved.

## Speech recognition

| Recipe | Reference words | Baseline word error | New word error | Baseline speech time | New speech time |
|---|---:|---:|---:|---:|---:|
| Masala chai | 36 | 41.7% | 8.3% | 145.30 s | 14.73 s |
| Aloo paratha | 76 | 52.6% | 14.5% | 129.24 s | 14.33 s |
| Dal tadka | 79 | 82.3% | 10.1% | 170.13 s | 20.70 s |
| Paneer butter masala | 42 | 100.0% | 50.0% | 141.13 s | 17.36 s |

The original eight windows contained 233 reference words. Substitutions, insertions and deletions fell from 162 to 43, or 69.5% to 18.5%. I kept the original audio intervals and Devanagari reference text fixed. I used `media.asr_score` with spelling folding off. The four source files matched their baseline SHA-256 hashes. The model comparison used these windows during development.

As a separate check after selecting the model, I transcribed the baseline window closest to the midpoint of each video. Errors fell from 73 to 15 across 107 reference words. These are assistant listening references with no independent human review. Spelling, English loanwords and word boundaries affect the score. This sample cannot estimate complete-video accuracy, especially for omitted speech.

## Complete local pipeline

| Recording | Configuration | Time (s) | Steps | Questions | OCR amounts | Visual matches / attempts | Peak Python MiB |
|---|---|---:|---:|---:|---:|---:|---:|
| Masala chai | Whisper baseline | 183.23 | 6 | 5 | 0 | 0/1 | 713.2 |
| Masala chai | IndicConformer only | 46.07 | 9 | 6 | 0 | 0/1 | 848.1 |
| Masala chai | Combined | 44.00 | 11 | 7 | 0 | 0/1 | 850.8 |
| Aloo paratha | Whisper baseline | 150.66 | 4 | 2 | 0 | 0/0 | 704.5 |
| Aloo paratha | IndicConformer only | 93.10 | 6 | 4 | 0 | 1/1 | 845.1 |
| Aloo paratha | Combined | 103.41 | 8 | 6 | 0 | 1/1 | 847.2 |
| Dal tadka | Whisper baseline | 201.91 | 8 | 5 | 0 | 0/1 | 720.8 |
| Dal tadka | IndicConformer only | 56.66 | 9 | 8 | 0 | 0/1 | 845.1 |
| Dal tadka | Combined | 52.21 | 14 | 12 | 0 | 0/1 | 782.2 |
| Paneer butter masala | Whisper baseline | 156.48 | 2 | 1 | 0 | 0/0 | 721.3 |
| Paneer butter masala | IndicConformer only | 29.70 | 7 | 5 | 0 | 0/0 | 848.0 |
| Paneer butter masala | Combined | 52.01 | 8 | 6 | 4 | 0/0 | 752.2 |

Total runtime fell from 692.28 seconds to 225.53 seconds with the recognizer change alone. The combined run took 251.63 seconds. Speech text and window boundaries were identical in both new runs. Each cell reports one complete run in a fresh Python process. Development reruns included paratha after restoring a rolling match, paneer after a display fix, and dal after revising long-step handling. The final grouping rule was replayed on the other three saved extractions and produced identical instructions and vision selections. The table reports the last full run of each file. System load and local vision model caching were uncontrolled. Python memory excludes separate model processes. A zero attempt count means no frame met the selection criteria.

## Reading the results

Chai regained the jar, spice roasting and straining passages. Paratha regained the first rolling passage and the later visual match at 92.53 seconds. Dal regained the missing ghee and cumin passage. Some groups still contain introductions or unclear quantities. More steps and more questions do not establish a complete recipe.

Paneer remains the hardest speech sample. Four of nine visually noted ingredient events were read correctly. We verified three chopped tomatoes, 200 grams of paneer, two tablespoons of cream and one teaspoon of optional honey. The two oil additions, butter, chilli powder and cashew range went unread. This event check includes ranges outside the parser’s vocabulary. The other three samples had no comparable set of visible amounts.

## Additional winter check

A final run of the original gajar ka halwa video took 62.65 seconds and returned 15 steps, seven readings, nine questions and two visual matches on three attempts. The earlier reviewed example had 14 steps, seven readings, ten questions and two matches. Both pours at 64.61 and 121.45 seconds were recovered. The model rated both frames as limited quality.

In the [reviewed winter example](../contracts/winter.json), step 8 (`s7`) lists the pour at 121.45 seconds before the Hindi summary at 128.8 seconds. The question stays attached to that later speech reference. The sugar and cardamom quantities come from separate on-screen labels. The frame alone establishes neither the ingredient nor its amount.

An intermediate run missed the second pour because the recognizer confused the Hindi verb for adding with the noun for lentils. The action classifier now disambiguates these words after a small set of explicit ingredient names. It preserves the original transcript and leaves lentil names alone. The pattern did not occur in the four benchmark transcripts.

An early combined build dropped long speech groups and returned only four halwa steps. The revised splitter keeps qualifying instructions at their original timestamps. The full quote remains available as evidence, although the reader may still show a generic replay prompt for the onion warning in dal.

## Reproduction

Follow [local Hindi setup](hindi-ocr.md). Run `python benchmark_pipeline.py <path-to-video>` once per clip. Select `VIRASAT_HINDI_ENGINE=whisper` or `VIRASAT_HINDI_ENGINE=ctc` in the shell. This compares engines with the current step and OCR code. The original baseline used the older commit. Raw audio, frames, text and hand-scored references remain private.

The linked sources are [Kavita Kitchen](https://www.youtube.com/watch?v=WKpnR6-iUog), CookingShooking Hindi for [paratha](https://www.youtube.com/watch?v=ZxJIGtkt56M) and [dal](https://www.youtube.com/watch?v=Hvblku0uoYk), and [Zayka Ka Tadka](https://www.youtube.com/watch?v=RPDq40e7THk).
