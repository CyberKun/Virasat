"""Single-turn Strands Agents using Virasat's constrained local Qwen transport."""
import base64
import json

from strands import Agent, ModelRetryStrategy
from strands.models.model import Model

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


class AgentCompact(CompactLocal):
    def _turn(self, role, prompt, image, complete):
        model = LocalCompletion(complete, self.cfg["model_id"])
        agent = Agent(name=f"virasat-{role}", model=model, tools=[], callback_handler=None,
                      retry_strategy=ModelRetryStrategy(max_attempts=1))
        blocks = [{"text": prompt}]
        if image:
            blocks.insert(0, {"image": {"format": "jpeg", "source": {"bytes": image}}})
        result = agent(blocks, limits={"turns": 1})
        if model.calls != 1 or result.stop_reason != "end_turn":
            raise ValueError("Incomplete local agent turn")
        return result.message["content"][0]["text"]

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
