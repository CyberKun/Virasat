"""Sprint 12: prefer the compact Strands Agent route where it is verified to run.

``VIRASAT_LOCAL_ENGINE=prefer-strands`` (process-only) asks agents.local_pipeline
to serve Full recipe and Cooking Rescue with one tool-free Strands Agent turn
per role on the verified local Windows runner, the same route as
``strands-compact``. The decision is made before any generation:

* SDK importable and runner started: the compact Agent route serves the request.
* SDK missing: the pre-Sprint 12 ``auto`` route serves it (direct compact
  runner, else the shared local provider). Reason ``sdk-missing``.
* Runner unavailable (other platform, configuration or bundle, or startup
  failed within its limit): the shared local provider serves it, exactly as
  ``auto`` does when the runner is unavailable. No second runner start.
  Reason ``unsupported-platform`` or ``verified-runner-unavailable``.

A fallback is logged as a warning with its reason and recorded for
diagnostics. Nothing changes engine once a model call has started: errors
from a call propagate with no retry and no second engine. Unset and ``auto``
are unchanged. ``strands-compact`` stays strict and fails closed.
"""
from __future__ import annotations

import logging
import os
import time

from . import s11_strands

log = logging.getLogger(__name__)

PREFER = "prefer-strands"
STRICT = "strands-compact"
AGENT_PATH = s11_strands.COMPACT_AGENT
SDK_MISSING = "sdk-missing"
UNSUPPORTED_PLATFORM = "unsupported-platform"
RUNNER_UNAVAILABLE = "verified-runner-unavailable"
STARTUP_LIMIT = 60  # seconds, as for the verified strands-compact route; also capped at half the HTTP timeout


def sdk_missing() -> str | None:
    """Return a reason when the Strands SDK pieces used by the compact Agent cannot be imported."""
    try:
        from strands import Agent, ModelRetryStrategy  # noqa: F401
        from strands.models.model import Model  # noqa: F401
        from . import strands_compact  # noqa: F401
    except ImportError:
        return SDK_MISSING
    return None


def open_agent(cfg: dict, stack, *, startup_limit: float = STARTUP_LIMIT):
    """Return (AgentCompact, None) or (None, reason). Starts at most one runner, scoped to ``stack``."""
    if stack is None:
        return None, RUNNER_UNAVAILABLE
    from .local_compact import open_model
    from .strands_compact import AgentCompact
    local = open_model(cfg, stack, startup_limit=startup_limit)
    if local is None:
        return None, UNSUPPORTED_PLATFORM if os.name != "nt" else RUNNER_UNAVAILABLE
    return AgentCompact(local.runner, cfg), None


def selection(engine: str, rescue: bool, actual: str, reason: str | None = None) -> dict:
    """Log which route serves this request, and why when it is not the preferred one."""
    record = {"engine": engine, "scope": "rescue" if rescue else "full", "selected": AGENT_PATH,
              "actual": actual, "fallback": reason or ""}
    if reason:
        log.warning("Local engine %s fell back before inference: scope=%s actual=%s reason=%s",
                    engine, record["scope"], actual, reason, extra={"s12": record})
    else:
        log.info("Local engine %s selected: scope=%s actual=%s", engine, record["scope"], actual,
                 extra={"s12": record})
    return record


def traced_agent(call, agent, engine: str):
    """Trace one role and require exactly one completed Strands Agent turn for it."""
    def wrapper(role, system, content):
        before = len(agent.turns)
        started = time.monotonic()
        try:
            result = call(role, system, content)
        except BaseException as exc:
            s11_strands._emit(engine, role, AGENT_PATH, s11_strands._status(exc), time.monotonic() - started,
                              sdk_turns=len(agent.turns) - before)
            raise
        turns = len(agent.turns) - before
        if turns != 1:
            s11_strands._emit(engine, role, AGENT_PATH, "unobserved", time.monotonic() - started, sdk_turns=turns)
            raise RuntimeError(f"{role}: expected one completed Strands Agent turn, observed {turns}")
        s11_strands._emit(engine, role, AGENT_PATH, "ok", time.monotonic() - started, sdk_turns=turns)
        return result
    return wrapper
