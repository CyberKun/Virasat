"""Default operations backed by the repository's core module, imported lazily.

core.py is staged next to this package by prepare.py. Nothing here copies or
reimplements recipe inference. When agents/ or media/ or a local model is not
available, core raises ImportError or RuntimeError and the adapter answers 503.
"""
from __future__ import annotations

import sys

from .adapter import NoDirections, Operations


def _core():
    import core  # staged public source, never the repository root on Lambda
    return core


def analyze(path, workdir, *, mode, hindi):
    core = _core()
    try:
        return core.analyze(path, workdir, mode=mode, hindi=hindi)
    except ValueError as exc:
        # agents.draft is loaded by core.analyze before it can raise NoDirections.
        draft = sys.modules.get("agents.draft")
        if draft is not None and isinstance(exc, getattr(draft, "NoDirections", ())):
            raise NoDirections() from None
        raise


def check(step, jpeg):
    return _core().check(step, jpeg)


def validate(recipe, observations):
    _core().validate(recipe, observations)


def load() -> Operations:
    core = _core()
    return Operations(analyze=analyze, check=check, validate=validate, words=core.words)
