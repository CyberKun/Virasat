"""Local recipe pipeline using installed Ollama models on loopback.

This is the module the server imports. It has the same interface as
agents.pipeline but only ever talks to a locally installed Ollama model. It
never contacts Bedrock or Ollama Cloud and never falls back to them: if the
local model is missing, the server is down or a call misses its deadline, it
raises RuntimeError.

The compact Windows runner is request-scoped. Other installations use the
existing Strands adapter. Both photo paths use Cooking Rescue's decision rules.
"""
from __future__ import annotations

from contextlib import ExitStack
from pathlib import Path
import time

from . import engine


def _shared_budget(model, seconds):
    """Share a single inference allowance across observation, composition and review."""
    until = time.monotonic() + seconds

    def call(role, system, content):
        remaining = until - time.monotonic()
        if remaining <= 0:
            raise RuntimeError("Local recipe inference exceeded its time budget")
        model.deadline = remaining
        result = model(role, system, content)
        if time.monotonic() >= until:
            raise RuntimeError("Local recipe inference exceeded its time budget")
        return result

    return call


def _setup(provider, *, rescue: bool = False, stack=None):
    """Return (provider, max_frames). Settings errors surface as RuntimeError."""
    try:
        from . import ollama_local

        cfg = ollama_local.settings()
    except ValueError as exc:
        raise RuntimeError(f"Local model configuration error: {exc}") from exc
    if provider is not None:
        return provider, cfg["max_frames"]
    try:
        deadline = cfg["rescue_deadline"] if rescue else cfg["deadline"]
        from .local_compact import open_model
        model = open_model(cfg, stack) if stack is not None else None
        if model is None:
            model = ollama_local.provider(cfg, deadline=deadline)
        elif not rescue:
            deadline = ollama_local.settings(detailed=True)["deadline"]
        return _shared_budget(model, deadline), cfg["max_frames"]
    except ImportError as exc:
        raise RuntimeError("Local inference dependencies are missing; see docs/dev-log/agents/HANDOFF.md") from exc


def build_recipe(observations: dict, workdir: Path, *, provider=None) -> dict:
    with ExitStack() as stack:
        chosen, max_frames = _setup(provider, stack=stack)
        return engine.build_recipe_with(observations, Path(workdir), chosen, max_frames=max_frames)


def assess(step: dict, jpeg: bytes, *, provider=None) -> dict:
    from .rescue import rescue_with

    with ExitStack() as stack:
        # Validate and downsize the photo before launching a local process.
        def check(role, system, content):
            chosen, _ = _setup(provider, rescue=True, stack=stack)
            return chosen(role, system, content)

        return rescue_with(step, jpeg, check)
