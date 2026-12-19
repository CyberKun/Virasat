"""Bedrock-backed recipe pipeline (disconnected).

Same interface as agents.local_pipeline. The server imports only the local
pipeline; this module exists for a future Bedrock run and refuses to make any
request unless VIRASAT_ALLOW_CLOUD=1. It never falls back to another model.
"""
from __future__ import annotations

from pathlib import Path

from . import engine


def _provider(provider):
    if provider is not None:
        return provider
    from . import bedrock

    return bedrock.provider()  # RuntimeError unless VIRASAT_ALLOW_CLOUD=1


def build_recipe(observations: dict, workdir: Path, *, provider=None) -> dict:
    return engine.build_recipe_with(observations, Path(workdir), _provider(provider))


def assess(step: dict, jpeg: bytes, *, provider=None) -> dict:
    return engine.assess_with(step, jpeg, _provider(provider))
