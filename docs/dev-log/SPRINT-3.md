# Virasat Sprint 3

## Shared rules

Read your section and the relevant existing implementation. Start coding immediately. All three sessions share a checkout. Create only the files assigned to you. Leave the dashboard, existing code, public API and saved examples alone. Codex will integrate your modules, run models, acquire licensed media and test the app. No git writes, subagents, private files, model calls, downloads, installations, external services, cloud resources, credentials, deployment or spending. Use Python 3.12 standard library and installed project dependencies. Run focused offline tests from the repo root with .\.venv\Scripts\python.exe -m unittest followed by your module name. No blanket discovery. Write the short handoff in your assigned file with interface, tests, limitations and one example. Stop after reporting.

## A — Session 1. Preserve the cook's stopping cue

Create agents/cues.py, agents/tests/test_cues.py and agents/CUES.md only. Read agents/draft.py, media/directions.py and contracts/demo.json. No frontend work.

Implement spoken_cue(text: str) -> str | None. Return an exact contiguous substring of the original instruction that explains a visible, audible or tactile change to watch for, including the conditional wording and any negation. Examples include “until the milk stops pooling”, “jab tak ghee alag na ho jaye” and “जब तक गाजर नरम न हो जाए”. Preserve case, Unicode and meaning. When ambiguous, prefer None over an invented stopping point. Abstain on standalone durations, heat settings, vague quantities, questions, unsafe claims, unrelated chatter and commands with no observable cue. Avoid returning the entire instruction when the cue can be isolated. Do not change draft.py. Test at least 24 distinct English, Hindi and mixed sentences, including hard negatives and punctuation-free speech. Confirm every result is a literal substring. Report synthetic cases only.

## B — Session 2. Check transcription quality

Create media/asr_score.py, media/tests/test_asr_score.py and media/ASR_SCORE.md only. Read media/directions.py and media/transcribe.py. Build an offline evaluation helper, not a runtime transcript filter.

Implement score_transcript(reference: list[dict], observed: list[dict]) -> dict for lists of {start, end, text}. Compare a manually transcribed reference to Whisper output. Return JSON-safe counts for word substitutions, deletions, insertions, reference word count, WER (null for empty reference), plus missed negations, missed measurements and action matches. Document definitions and limitations. Handle punctuation, case, Devanagari combining marks, splits/merges and shifted boundaries without comparing by list index. Reuse classify. Never guess translations between scripts or treat empty output as success. Do not expose transcript text in the report. Include deterministic tests for split speech, missing “mat”, changed quantities, repeated actions, unavailable reference and silence. No accuracy claims based on toy data.

## C — Session 3. Make full recipe generation fit the laptop

Create agents/frame_budget.py, agents/tests/test_frame_budget.py and agents/FRAME_BUDGET.md only. Read agents/engine.py, agents/draft.py, media/directions.py and evaluation/pasta-75.json. No changes to providers, prompts, rescue or validators.

Implement select_frames(observations: dict, limit: int = 1) -> list[dict]. Rank existing frames for a small local vision model using timestamped speech. Prefer frames inside short, affirmative, visibly testable actions. Give priority to ambiguous gestures over an equally good ordinary action. Avoid negated, unrelated, distant and purely spoken measurements. Return the original frame dicts in chronological order with no duplicates or mutation. Allow zero frames. No hard-coded timestamps or dish names. Treat no speech as insufficient for this speech-guided selector. Keep computation bounded. Test the saved pasta observations (the combining step should win), synthetic Hindi/Hinglish, long pauses, competing actions, negation, empty inputs and invalid limits. Explain tradeoffs. Codex will wire this into the local path and benchmark it.
