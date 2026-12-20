# Virasat development timeline

## Published milestones

| Revision | What changed |
| --- | --- |
| [PR #7](https://github.com/CyberKun/Virasat/pull/7) | The public walkthrough connected the licensed recording to a family note. |
| [PR #8](https://github.com/CyberKun/Virasat/pull/8) | Documented the local Strands execution and Winter Kitchen demo. |
| [Local integrations](local-integrations.md) | Checked local Strands, OpenSearch and SAM CLI integrations. |
| [Routing and search](routing-and-search.md) | Added engine selection, Cedar authorization and optional local job handling. |
| [Baseline](baseline-validation.md) | Established the comparison run for five recordings and their photo checks. |
| [Recipe validation](recipe-validation.md) | Retained a previously missed paneer instruction and tested Hindi and visual evidence checks. |
| [Winter Kitchen version 8](public-qa.md) | Published [b745117](https://github.com/CyberKun/Virasat/commit/b745117c258ac9d22b4ece696f082c17633e7f48) on 20 December 2026. All 27 public browser checks passed. |

## Before the first source publication

All times are IST (UTC+05:30), December 2026. The team developed in a shared
working directory. Git contained only the ownership commit before the first
source publication. The application commits group the resulting work by
component at publication time. They are not individual development milestones.

These entries report file creation or last-write times recorded on the
development machine before publication. They help locate milestones, but
cannot establish when a feature was started, finished or tested. Only the
Git entry below is a historical commit time.

| December | IST | Event and source |
|---|---|---|
| 18 | 23:37:28 | [Initial design brief](dev-log/WORK.md) created |
| 18 | 23:59:37 | Git commit [cf21d1a](https://github.com/CyberKun/Virasat/commit/cf21d1a) assigned code ownership |
| 19 | 00:04:50 | [Initial web notes](dev-log/web/HANDOFF.md) last written |
| 19 | 00:11:23 | [Media notes](dev-log/media/HANDOFF.md) last written |
| 19 | 01:27:55 | [Recorded pasta notes](../contracts/pasta.json) last written |
| 19 | 01:54:48 | [Recipe processing brief](dev-log/recipe-processing.md) created |
| 19 | 01:58:01 | [Four-clip evaluation](../evaluation/decode.json) last written |
| 19 | 02:36:51 | [Hindi and Hinglish notes](dev-log/media/implementation.md) created |
| 19 | 02:48:22 | [Evidence quality brief](dev-log/evidence-quality.md) created |
| 19 | 02:56:14 | [Transcription scorer notes](dev-log/media/ASR_SCORE.md) last written |
| 19 | 02:57:34 | [Frame selection notes](dev-log/agents/FRAME_BUDGET.md) last written |
| 19 | 03:01:47 | [Stopping cue notes](dev-log/agents/CUES.md) last written |
| 19 | 03:10:09 | [Family cookbook brief](dev-log/family-cookbook.md) created |
| 19 | 03:17:45 | [Family vault notes](dev-log/web/VAULT.md) last written |
| 19 | 03:18:50 | [Family editor notes](dev-log/web/EDITOR.md) last written |
| 19 | 13:14:17 | [Guided experience brief](dev-log/guided-experience.md) created |
| 19 | 13:21:05 | [Illustration notes](dev-log/web/ILLUSTRATION5.md) last written |
| 19 | 13:22:08 | [Upload notes](dev-log/web/UPLOAD5.md) last written |
| 19 | 13:23:12 | [Recipe reader notes](dev-log/web/READER5.md) last written |
| 19 | 13:26:18 | [Offline flow tests](../web/src/test/flows.test.tsx) last written |
