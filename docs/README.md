# Virasat documentation

[Project overview](../README.md) · [Watch the demo on YouTube (2:54)](https://youtu.be/KZwVDPrAPpI) · [Interactive walkthrough](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/?view=walkthrough) · [Winter Hacks submission](submission.md)

## Try the project

| Goal | Guide |
| --- | --- |
| Follow a spoken instruction and inspect the gesture | [Winter Kitchen walkthrough and public browser checks](public-qa.md) |
| Process a recording on your computer | [Install and run](../README.md#running-the-real-pipeline-locally) · [Modes and tests](development.md) · [Hindi speech and screen readings](hindi-ocr.md) |
| Verify the four Strands calls | [Local execution and demo runbook](demo-runbook.md#show-aws-strands-running-locally) |
| Review what a saved recipe contains | [Example responses](../contracts) · [Browser storage and public checks](public-qa.md) |
| Interpret a photo result | [Guidance for cooks](../README.md#reliability-and-safeguards) · [Photo controls](full-validation.md#photo-controls-after-the-first-pass) |

## Check the results

Start with the [five-recording comparison](recipe-validation.md). Review the [baseline results](baseline-validation.md) or [repeat the Full recipe tests](full-validation.md).

- **Speech and measurements** · [Original Hindi comparison](hindi-benchmark.md) · [Paneer follow-up](paneer-quality.md)
- **Timing and evidence** · [Performance](performance.md) · [Frame selection](../evaluation/adaptive.md) · [Saved transcript evaluation](../evaluation/README.md)
- **Optional integrations** · [Local integrations](local-integrations.md) · [Routing and search](routing-and-search.md) · [Proposed cloud budget](aws-demo-budget.md)

## Provenance

[Media credits](media-validation.md) · [Code license](../LICENSE) · [Build timeline](timeline.md) · [Archived development notes](dev-log/README.md)
