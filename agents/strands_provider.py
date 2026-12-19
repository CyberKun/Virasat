"""Run one pipeline role through AWS Strands Agents and return a plain dict.

Two official Strands interfaces are supported:

* ``agent``: a fresh ``strands.Agent`` with no tools, invoked with
  ``structured_output_model``. Strands exposes the schema as a tool and
  validates the reply. ``Limits`` bound turns, repair attempts and tokens.
* ``native``: the provider's own ``Model.structured_output`` method. For
  Ollama this sends the JSON schema as the ``format`` field, so the server
  constrains decoding to the schema in exactly one request, which suits small
  local models whose tool calling is less reliable.

The ``rescue`` role uses neither: it streams a short plain-text answer through
the Strands ``Model.stream`` interface, which worked on CPU with one image
when structured generation did not.

All modes raise RuntimeError when the model cannot be reached or misses its
deadline, and ValueError when it returns no valid structured output. Each
call logs its role, outcome and elapsed time; only exception types are logged
otherwise, because messages from providers can echo request content.
"""
from __future__ import annotations

import asyncio
import logging
import threading
import time

log = logging.getLogger(__name__)

MAX_TURNS = 2              # one answer plus at most one schema repair
MAX_STRUCTURED_ATTEMPTS = 1
MAX_TEXT_CHARS = 1200      # plain-text answers longer than this are cut and marked truncated


def _run(coro_factory):
    """Run a coroutine to completion, also when the caller already has a loop."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro_factory())
    box = {}

    def worker():
        try:
            box["value"] = asyncio.run(coro_factory())
        except BaseException as exc:  # re-raised in the caller's thread
            box["error"] = exc

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    thread.join()
    if "error" in box:
        raise box["error"]
    return box["value"]


class StrandsProvider:
    """Callable ``(role, system, content) -> dict`` backed by a Strands model.

    ``model_factory(role)`` returns a configured Strands ``Model``. It is the
    only place a network client is created, so gates live there.
    """

    def __init__(self, model_factory, *, mode: str = "agent", max_tokens: dict[str, int] | None = None,
                 brief: bool = False, deadline: float | None = None):
        if mode not in ("agent", "native"):
            raise ValueError("mode must be 'agent' or 'native'")
        if deadline is not None and not 0 < deadline <= 3600:
            raise ValueError("deadline must be between 0 and 3600 seconds")
        self._factory = model_factory
        self.mode = mode
        self._max_tokens = max_tokens or {}
        self.brief = brief
        self.deadline = deadline  # wall-clock limit per call, on top of the HTTP timeout

    def __call__(self, role: str, system: str, content: list[dict]) -> dict:
        started = time.monotonic()
        outcome = "error"
        try:
            result = self._call(role, system, content)
            outcome = "ok"
            return result
        except ValueError:
            outcome = "invalid"
            raise
        except RuntimeError:
            outcome = "unavailable"
            raise
        finally:
            # Role, outcome and timing only: never prompts, transcripts or images.
            log.info("Model call role=%s outcome=%s elapsed=%.1fs", role, outcome, time.monotonic() - started)

    def _call(self, role: str, system: str, content: list[dict]) -> dict:
        from pydantic import ValidationError
        from strands.types.exceptions import StructuredOutputException

        model = self._factory(role)  # gate errors (RuntimeError) propagate unchanged
        try:
            if role == "rescue":
                return self._text(model, system, content, self._max_tokens.get(role))
            if self.brief and role != "assess":
                from .brief import generate
                return self._bounded(lambda: generate(model, role, system, content))
            from .schemas import SCHEMAS
            schema = SCHEMAS[role]
            if self.mode == "native":
                output = self._native(model, schema, system, content)
            else:
                output = self._bounded(lambda: self._agent(model, schema, system, content, role))
        except (StructuredOutputException, ValidationError) as exc:
            raise ValueError(f"{role}: model did not return valid structured output") from exc
        except ValueError as exc:  # Strands native parsing failure, empty or truncated JSON
            raise ValueError(f"{role}: model did not return valid structured output") from exc
        except RuntimeError:
            raise
        except Exception as exc:
            log.warning("Model call failed for %s: %s", role, type(exc).__name__)
            raise RuntimeError(f"{role}: model unavailable ({type(exc).__name__})") from exc
        if output is None:
            raise ValueError(f"{role}: no structured output")
        if not isinstance(output, schema):
            output = schema.model_validate(output)
        return output.model_dump(mode="json")

    def _limit(self, coro):
        """Apply the wall-clock deadline to a coroutine."""
        if self.deadline is None:
            return coro
        return asyncio.wait_for(coro, self.deadline)

    def _bounded(self, fn):
        """Run a blocking call in a worker thread and stop waiting at the deadline."""
        if self.deadline is None:
            return fn()
        box = {}

        def worker():
            try:
                box["value"] = fn()
            except BaseException as exc:
                box["error"] = exc

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        thread.join(self.deadline)
        if thread.is_alive():
            raise TimeoutError("model call exceeded its deadline")
        if "error" in box:
            raise box["error"]
        return box["value"]

    def _native(self, model, schema, system, content):
        messages = [{"role": "user", "content": content}]

        async def collect():
            result = None
            async for event in model.structured_output(schema, messages, system_prompt=system):
                if isinstance(event, dict) and "output" in event:
                    result = event["output"]
            return result

        return _run(lambda: self._limit(collect()))

    def _text(self, model, system, content, max_tokens):
        """Plain streamed text, capped by tokens, characters and the deadline.

        Returns {"text": str, "truncated": bool}. ``truncated`` is True when the
        model stopped at its token limit, so the caller can distrust the last line.
        """
        if max_tokens:
            model.update_config(max_tokens=max_tokens)
        messages = [{"role": "user", "content": content}]

        async def collect():
            parts, size, stop = [], 0, None
            async for event in model.stream(messages, system_prompt=system):
                delta = event.get("contentBlockDelta", {}).get("delta", {})
                if "text" in delta:
                    parts.append(delta["text"])
                    size += len(delta["text"])
                    if size > MAX_TEXT_CHARS:
                        stop = "max_tokens"
                        break
                if "messageStop" in event:
                    stop = event["messageStop"].get("stopReason")
            return {"text": "".join(parts)[:MAX_TEXT_CHARS], "truncated": stop == "max_tokens"}

        return _run(lambda: self._limit(collect()))

    def _agent(self, model, schema, system, content, role):
        from strands import Agent, ModelRetryStrategy
        from strands.types.agent import Limits

        agent = Agent(
            model=model,
            tools=[],
            system_prompt=system,
            callback_handler=None,
            retry_strategy=ModelRetryStrategy(max_attempts=2),
            name=f"virasat-{role}",
        )
        limits = Limits(turns=MAX_TURNS, structured_output_attempts=MAX_STRUCTURED_ATTEMPTS)
        if role in self._max_tokens:
            limits["output_tokens"] = self._max_tokens[role] * MAX_TURNS
        result = agent(content, structured_output_model=schema, limits=limits)
        if result.structured_output is None:
            raise ValueError(f"no structured output (stop reason {result.stop_reason})")
        return result.structured_output
