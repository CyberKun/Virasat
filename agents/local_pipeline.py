"""Local recipe pipeline: Strands Agents + Ollama on loopback.

This is the module the server imports. It has the same interface as
agents.pipeline but only ever talks to a locally installed Ollama model. It
never contacts Bedrock or Ollama Cloud and never falls back to them: if the
local model is missing, the server is down or a call misses its deadline, it
raises RuntimeError.

``assess`` uses the Cooking Rescue path (agents.rescue): one photo, one short
plain-text answer, fixed decision rules. Structured multi-field JSON was too
slow or empty on CPU with qwen3-vl:2b.
"""
from __future__ import annotations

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


def _setup(provider, *, rescue: bool = False):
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
        model = ollama_local.provider(cfg, deadline=deadline)
        return _shared_budget(model, deadline), cfg["max_frames"]
    except ImportError as exc:
        raise RuntimeError("Local inference dependencies are missing; see agents/HANDOFF.md") from exc


def build_recipe(observations: dict, workdir: Path, *, provider=None) -> dict:
    chosen, max_frames = _setup(provider)
    return engine.build_recipe_with(observations, Path(workdir), chosen, max_frames=max_frames)


def assess(step: dict, jpeg: bytes, *, provider=None) -> dict:
    from .rescue import rescue_with

    chosen, _ = _setup(provider, rescue=True)
    return rescue_with(step, jpeg, chosen)
