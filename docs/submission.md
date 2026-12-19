# Virasat · Andaaz Se

Winter in many Indian homes means gajar ka halwa. A family cook can say
“thoda sa” while measuring by hand, or decide the carrots are ready by
looking at the pan. A beginner reading a transcript misses those moments.

Virasat turns a narrated cooking video into timestamped notes. It preserves
spoken stopping cues, flags unclear quantities and lets a family member add
corrections and memories without changing the original evidence. A saved
copy stays in that browser. The vault saves text and excludes video and photos.

## Where AWS fits

We use the open-source Strands Agents SDK locally. It streams a selected
image through its Ollama model adapter to Qwen3-VL 2B. Our code checks
whether the action matches the narration before attaching visual evidence.
If vision fails, the app can still return speech notes. No AWS cloud endpoint
is required for this path.

## Evidence and limits

The licensed pasta excerpt produced four notes and one matched action.
The illustrated halwa walkthrough uses scripted answers. Hindi cue tests
use synthetic text. Real Hindi speech accuracy, complete recipe generation
and live pan assessment remain unverified or experimental.

## Tools and credits

We used Kiro and OpenAI ChatGPT/Codex for planning, implementation, testing,
debugging, integration and documentation. Runtime models are Whisper and
Qwen3-VL. See [media credits](media-validation.md) for the source footage
and licences. The bundled pasta video is a 75-second excerpt of Northampton
Community Television's *Cooking with Laura Homemade Pasta*, trimmed and
transcribed under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/).
