# Paneer and four-video quality checks

The baseline is the **combined** run in the [previous Hindi benchmark](hindi-benchmark.md). Both runs used Detailed Hindi notes on the original local MP4s. Each input was checked against the original SHA-256 manifest. The pipeline used local CPU inference, Tesseract and the existing local vision model. No paid services or external inference were used.

## Results

Each pair shows the previous combined run followed by the final run. Visual counts show accepted matches divided by attempted model calls.

| Recipe | Sample word error | OCR events | Visual matches | Steps | Runtime (s) |
|---|---:|---:|---:|---:|---:|
| Masala chai | 8.3% → 8.3% | 0 → 0 | 0/1 → 0/3 | 11 → 11 | 44.00 → 90.38 |
| Aloo paratha | 14.5% → 14.5% | 0 → 0 | 1/1 → 1/1 | 8 → 8 | 103.41 → 47.08 |
| Dal tadka | 10.1% → 10.1% | 0 → 0 | 0/1 → 1/3 | 14 → 14 | 52.21 → 91.07 |
| Paneer butter masala | 50.0% → 35.7% | 4 → 9 | 0/0 → 1/2 | 8 → 8 | 52.01 → 211.73 |
| Total | 18.5% → 15.9% | 4 → 9 | 1/3 → 3/9 | 41 → 41 | 251.63 → 440.26 |

Total runtime increased by 75%. Speech processing rose from 69.67 to 86.77 seconds and vision from 95.85 to 234.55 seconds. More recipes gained a match while the fraction of calls yielding a match remained one in three. All three accepted predictions were rated limited quality. Paratha retained the rolling match at 92.53 seconds. Its final visual call took 6.4 seconds compared with 70.35 seconds in the previous benchmark, so model warm-up and load could explain much of the difference.

## Transcription

The same eight reference passages cover 233 words. The paneer passages cover 42 words at 66.8–74.9 and 147.85–157.35 seconds. Word error rate counts insertions, deletions and substitutions. Scoring used the original reference text and intervals with spelling folding off. These were development samples, so the numbers describe those passages only. The four additional midpoint excerpts are also known to the developer.

The recognizer can retry low-confidence speech once at 85% speed. It leaves window boundaries intact. It recovered the cashew quantity twice in one window. The chilli-powder passage still contains incorrect words. The speech score excludes OCR and recipe formatting.

Errors dropped from 21 to 15 on the 42 paneer words. The other three clips had identical transcripts. Pooled errors dropped from 43/233 (18.5%) to 37/233 (15.9%). The separate midpoint excerpts stayed at 15 errors in 107 words, including 2 in 5 words for paneer. These excerpts do not show a gain outside the original benchmark.

## Paneer screen readings

The nine events below were checked visually against the video. Both appearances of the oil caption count separately. The check covers this set of events and does not establish recall on other videos. The other three recordings have no comparable annotated measurement set.

| First read (s) | Caption meaning | Previous run |
|---:|---|---|
| 6.14 | 1 teaspoon oil | Missed |
| 41.71 | 3 chopped tomatoes | Read |
| 59.46 | 200 grams paneer | Read |
| 63.76 | 2 tablespoons butter | Missed |
| 67.43 | 1/2 teaspoon red chilli powder | Missed |
| 70.50 | 8–10 cashews | Missed |
| 79.68 | 2 tablespoons cream | Read |
| 90.12 | 1 teaspoon honey, optional | Read |
| 125.66 | 1 teaspoon oil | Missed |

Each reading requires agreement across distinct timestamps. Caption cards sometimes list ingredients in advance. A reading alone does not show that an ingredient was added then.

## Visual evidence and cost

The original paneer check landed after the bottle left the pan. A short pour can now be checked just before a repeated spoon-measure caption if the narration names the same liquid. The selected frame at 5.54 seconds shows oil flowing from the bottle. The model saw a cropped frame without the transcript. It returned “Pouring” and the recipe retained the timestamp. A stirring frame at 43.54 seconds was rejected because the speech described an addition. The remaining time budget ruled out a third call.

Dal retained the stirring match at 116.15 seconds on both local model paths. The compact run took 91.07 seconds compared with 221.73 seconds on the expanded full-resolution run. The other two predictions differed across the two runs and neither was cited. Three chai frames were marked unclear. The first expanded paratha test took 196.42 seconds and produced no additional matches. Where the selected frames already cover rolling, kneading or chopping, the selector now keeps the original scene selection to avoid extra full-resolution calls.

The timings include a single final run per recording. Local model residency, system load and available memory varied. The two paneer vision calls took 148.23 seconds in total. During development three calls with the earlier frame selection took only 23.48 seconds. Timings should be remeasured before making latency promises.

## Reproduction

Follow the [local setup](hindi-ocr.md). Run `python benchmark_pipeline.py <video>` once per file with Hindi Detailed notes. The private comparison also needs the original hand-scored references and the previous run’s observations. Media, reference transcripts and frames remain local.
