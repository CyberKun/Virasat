# Virasat • Recipe processing

Read only your assigned section plus the shared rules here. This file supersedes the initial assignments in WORK.md. Inspect current code and your previous HANDOFF.md before editing. Implement, test and report, without waiting for a planning round.

## Shared rules

- Three sessions share a working tree. Only edit the paths listed for your session. Never revert concurrent changes. No git writes, deployment, external API calls, paid features, credentials, remote assets, new model downloads or subagents. Use installed dependencies. No additional seats or overages. If a step needs spend or external access, skip it and record the blocker.
- Codex owns root files, server.py, core.py, contracts, docs, integration, and live benchmarking. No session should load Ollama or Whisper weights while the others work. Run offline tests with injected providers. Do not claim real-world accuracy from fixtures. Do not touch private/ or change the bundled pasta media. No cloud fallback.
- Preserve current interfaces, exact timestamped evidence, model-independent speech mode, the illustrated sample and the saved recording. No fabricated model output, medical or food safety guarantees, or invented measurements. Leave an updated report in your own directory named implementation.md. Include changed files, test commands/results, remaining risks and anything Codex must integrate. End the session after reporting.

## A · Web experience

Own web/ except web/public/laura-pasta-75.webm. Keep /recording, its attribution, the four genuine notes and initial cue at 68.43 s. Keep /demo as the labelled illustrated halwa walkthrough. The real video is a pasta excerpt, never imply it is halwa. No external fonts or stock assets.

Design for an unfamiliar judge on a 390px phone and 1366px laptop. Show a visual change and a clear playback action on the first screen. Prioritise the recorded result with immediate access to the spoken quote, nearby frame and original playback. Avoid long prose and repeated calls to action. Make the upload option easy to find. Preserve the warm editorial cookbook aesthetic and the halwa interaction. Keep all three upload modes and make the difference between notes and a complete recipe clear. Ensure cook-along controls work with touch and keyboard, captions or transcript access, focus order, reduced motion, and no horizontal overflow. Ensure changing steps on the recorded example also seeks the paused player to the new evidence. Fix any stale notes across clips.

Run npm.cmd test and npm.cmd run build in web/. Add tests for step seeking and navigation. No live servers or automated browser telemetry. Record any unverified visual assumptions.

## B · Hindi and Hinglish

Own media/ and its tests only. Implement a new dependency-free media/directions.py exporting classify(text: str) -> dict with keys action (mix, pour, knead, roll, chop, add, heat, reduce, other or null), vague (boolean), negated (boolean), measurement (boolean). Codex will wire this into agents/draft.py. Do not edit agents/. Preserve original words in ASR and use Unicode normalisation only for classification. Include common Devanagari and Romanised kitchen verbs, household units, fractions, ambiguous quantities and conditional instructions. Distinguish lentils (dal) from add (daal do). Never turn a negative instruction into a positive one.

Check punctuation-free and split Whisper segments. Add an optional pure function group_segments(segments: list[dict]) -> list[list[dict]] grouping consecutive original segments without rewriting, inventing or duplicating timestamps. Respect long pauses and step boundaries. Keep current extract interface unchanged. Include offline fixtures covering at least 20 mixed-language cases, with hard negatives and ambiguous instructions. Report performance as fixture results only. Run focused unittest modules in media/.venv. No external speech synthesis.

## C · Local generation and Rescue Mode

Own agents/ except agents/draft.py. Keep public build_recipe, assess and provider signatures compatible. Preserve the current one-frame brief workflow, including its use by quick notes, and the disconnected Bedrock gate. Read agents/brief.py, engine.py, schemas.py, ollama_local.py and docs/media-validation.md. Six-frame structured generation timed out. Two frames returned empty JSON. Plain one-frame Strands streaming worked. Do not assume more tokens or retries solve this.

Prioritise a bounded local photo assessment path. Require visual evidence for proceed, continue or correct. When evidence is missing, negated, contradictory, blurry, unrelated, unsupported or malformed, abstain with a useful retake instruction. Do not invent a photoreal assessment when inference is unavailable. Keep the four decision values and existing API shape. Test the path using injected model responses for both wet and dry halwa, steam, unsupported dishes and contradictory findings.

Improve full recipe reliability by validating evidence identifiers, empty responses, truncated output and unsupported steps. Preserve the explicit positive-verdict requirement. Keep requests bounded and report role and elapsed time without logging prompts, transcripts or images. No unbounded retries or loosening of grounding checks. Run focused offline tests with agents/.venv. Do not invoke live models. Report any remaining limitations.
