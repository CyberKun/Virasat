"""Single-turn Strands Agents using Virasat's constrained local Qwen transport."""
import base64
import json
import re

from strands import Agent, ModelRetryStrategy
from strands.models.model import Model

from . import brief, engine, s12_grounding
from .local_compact import CompactLocal, _decode


class LocalCompletion(Model):
    """Adapt one schema-bound local completion to the Strands event protocol."""

    def __init__(self, complete, model_id):
        self.complete = complete
        self.model_id = model_id
        self.calls = 0

    def get_config(self):
        return {"model_id": self.model_id}

    def update_config(self, **kwargs):
        raise ValueError("Local completion settings are fixed")

    def structured_output(self, *args, **kwargs):
        raise NotImplementedError("The runner constrains generation directly")

    async def stream(self, messages, tool_specs=None, system_prompt=None, **kwargs):
        if self.calls or tool_specs or system_prompt or len(messages) != 1 or messages[0]["role"] != "user":
            raise ValueError("Expected a single local turn")
        self.calls += 1
        blocks = messages[0]["content"]
        prompt = blocks[-1]["text"]
        image = blocks[0]["image"]["source"]["bytes"] if len(blocks) == 2 else None
        value = self.complete(prompt, image)
        yield {"messageStart": {"role": "assistant"}}
        yield {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"text": json.dumps(value, ensure_ascii=False)}}}
        yield {"contentBlockStop": {"contentBlockIndex": 0}}
        yield {"messageStop": {"stopReason": "end_turn"}}


def _passes_through(exc):
    """Errors the compact transport already maps to the application's safe errors."""
    try:
        import httpx
    except ImportError:  # pragma: no cover - httpx is required by the compact runner
        return isinstance(exc, (ValueError, RuntimeError))
    return isinstance(exc, (ValueError, RuntimeError, httpx.HTTPError))


class AgentCompact(CompactLocal):
    def __init__(self, runner, cfg):
        super().__init__(runner, cfg)
        self.turns = []        # one role per Strands Agent turn that completed with end_turn
        self.fragments = set()  # segment ids whose instruction is cut off
        self.dropped = set()    # segment ids withheld from the model

    def _turn(self, role, prompt, image, complete):
        model = LocalCompletion(complete, self.cfg["model_id"])
        blocks = [{"text": prompt}]
        if image:
            blocks.insert(0, {"image": {"format": "jpeg", "source": {"bytes": image}}})
        try:
            agent = Agent(name=f"virasat-{role}", model=model, tools=[], callback_handler=None,
                          retry_strategy=ModelRetryStrategy(max_attempts=1))
            result = agent(blocks, limits={"turns": 1})
        except Exception as exc:
            # Never retried here. Map SDK failures to the errors core and the server already handle.
            if _passes_through(exc):
                raise
            if isinstance(exc, TimeoutError):
                raise RuntimeError("Local agent turn timed out") from exc
            if isinstance(exc, (KeyError, IndexError, TypeError)) or type(exc).__name__ in (
                    "MaxTokensReachedException", "StructuredOutputException"):
                raise ValueError("Incomplete local agent turn") from exc
            raise RuntimeError("Local Strands agent failed") from exc
        if model.calls != 1 or result.stop_reason != "end_turn":
            raise ValueError("Incomplete local agent turn")
        try:
            text = result.message["content"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ValueError("Incomplete local agent turn") from exc
        if not isinstance(text, str):
            raise ValueError("Incomplete local agent turn")
        self.turns.append(role)
        return text

    def _ask(self, role, prompt, fields, tokens, image=None):
        ask = super()._ask
        return _decode(self._turn(role, prompt, image,
                                  lambda text, jpeg: ask(role, text, fields, tokens, jpeg)), fields)

    def predict(self, image, prompt, choices):
        def complete(text, jpeg):
            return self.runner.predict(base64.b64encode(jpeg).decode("ascii"), text, choices)
        return json.loads(self._turn("observe", prompt, base64.b64decode(image), complete))

    def _motion_runner(self):
        return self

    def _prefix(self):
        prefix = super()._prefix()
        if self.refs and self.context:
            # A short command such as "Combine them" needs antecedents. The
            # context is never eligible for a quote or a new measurement.
            prefix += ("Earlier speech is context for pronouns only. Do not use it to support "
                       "added ingredients or amounts. Judge each step independently. "
                       "Reject incomplete instructions.\n"
                       + engine.data_block("context_data", self.context) + "\n")
        return prefix

    def _verify(self, content):
        try:
            return super()._verify(content)
        except KeyError as exc:
            raise ValueError("A review row does not match a drafted step") from exc

    def _compose(self, content):
        """Compose from actionable, complete sentences; keep each segment's original quote."""
        originals = {seg["id"]: seg for seg in brief.unpack(content[1])}
        self.context = {}
        shown, self.fragments, self.dropped = s12_grounding.prepare(list(originals.values()))
        content = [content[0], {"text": engine.data_block("transcript_data", shown)}, *content[2:]]
        draft = super()._compose(content)
        steps = []
        for step in draft["steps"]:
            key = step["speech"][0]["segment_id"]
            if key in self.fragments:
                words = engine.clean(self.sources[key]["text"], 300)
                if not self.extractive:
                    # The model's summary of a cut-off sentence may complete it. Use the cook's words.
                    if (self.refs.get(words, key) != key or engine.has_banned_claim(words) or len(words) < 4
                            or len(self.sources[key]["text"].strip()) > 300 or re.search(r"https?:|<|>", words)):
                        self.refs.pop(step["instruction"], None)
                        continue
                    self.refs.pop(step["instruction"], None)
                    self.refs[words] = key
                    step["instruction"] = words
                step["question"] = s12_grounding.review_question(words)
            step["speech"] = [dict(segment_id=key, quote=originals[key]["text"])]
            steps.append(step)
        # Review against the original segment, which is also the cited evidence.
        for key in self.sources:
            self.sources[key] = originals[key]
        previous = []
        remaining = 1200
        for key, seg in originals.items():
            if key in self.sources and previous and re.search(r"\b(them|it|this|these|those)\b", seg["text"], re.I):
                context = previous[-5:]
                length = sum(map(len, context))
                if length <= remaining:
                    self.context[key] = context
                    remaining -= length
            if key not in self.dropped and key not in self.fragments:
                previous.append(engine.clean(seg["text"], 180))
        draft["steps"] = steps
        return draft
