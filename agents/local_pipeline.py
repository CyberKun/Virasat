"""Local recipe pipeline using installed Ollama models on loopback.

This is the module the server imports. It has the same interface as
agents.pipeline but only ever talks to a locally installed Ollama model. It
never contacts Bedrock or Ollama Cloud and never falls back to them: if the
local model is missing, the server is down or a call misses its deadline, it
raises RuntimeError.

The compact Windows runner is request-scoped. Other installations use the
existing Strands adapter. Both photo paths use Cooking Rescue's decision rules.

Set ``VIRASAT_LOCAL_ENGINE=strands-compact`` for one Strands Agent turn per
role using the verified Windows runner, or ``strands`` for the separate
OllamaModel path. ``prefer-strands`` uses the strands-compact route when its
SDK and runner are available before generation and otherwise the auto route,
with a logged reason. Unset or ``auto`` keeps the behaviour above.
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


def _prior(cfg, rescue, stack, chosen_engine="auto", *, runner_tried=False):
    """The auto route: direct compact runner if the install allows it, else the shared provider."""
    from . import ollama_local, s11_strands
    try:
        deadline = cfg["rescue_deadline"] if rescue else cfg["deadline"]
        from .local_compact import open_model
        model = open_model(cfg, stack) if stack is not None and not runner_tried else None
        path = s11_strands.COMPACT
        if model is None:
            model = ollama_local.provider(cfg, deadline=deadline)
            path = s11_strands.DEFAULT_STRANDS
        elif not rescue:
            deadline = ollama_local.settings(detailed=True)["deadline"]
        return s11_strands.traced(_shared_budget(model, deadline), path, chosen_engine), cfg["max_frames"], path
    except ImportError as exc:
        raise RuntimeError("Local inference dependencies are missing; see docs/dev-log/agents/HANDOFF.md") from exc


def _compact_agent(cfg, rescue, stack, chosen_engine):
    """Return ((call, max_frames), None) for the compact Strands Agent route, or (None, reason)."""
    from . import ollama_local, s12_engine
    try:
        agent, reason = s12_engine.open_agent(cfg, stack)
    except ImportError as exc:
        raise RuntimeError("Local inference dependencies are missing; see docs/dev-log/agents/HANDOFF.md") from exc
    if agent is None:
        return None, reason
    deadline = cfg["rescue_deadline"] if rescue else ollama_local.settings(detailed=True)["deadline"]
    call = s12_engine.traced_agent(_shared_budget(agent, deadline), agent, chosen_engine)
    # One speech-linked frame at most; a zero-frame setting stays zero.
    return (call, min(cfg["max_frames"], 1)), None


def _setup(provider, *, rescue: bool = False, stack=None):
    """Return (provider, max_frames). Settings errors surface as RuntimeError."""
    try:
        from . import ollama_local, s11_strands

        cfg = ollama_local.settings()
        chosen_engine = s11_strands.engine_choice()
    except ValueError as exc:
        raise RuntimeError(f"Local model configuration error: {exc}") from exc
    if provider is not None:
        return provider, cfg["max_frames"]
    if chosen_engine in ("strands-compact", "prefer-strands"):
        from . import s12_engine
        missing = s12_engine.sdk_missing()
        if chosen_engine == "strands-compact":
            if missing:
                raise RuntimeError("VIRASAT_LOCAL_ENGINE=strands-compact needs the installed strands-agents SDK. "
                                   "No other engine was used.")
            opened, _ = _compact_agent(cfg, rescue, stack, chosen_engine)
            if opened is None:
                raise RuntimeError("strands-compact requires the verified local Windows model bundle")
            s12_engine.selection(chosen_engine, rescue, s12_engine.AGENT_PATH)
            return opened
        # prefer-strands: decide before any generation, then never switch.
        opened, reason = (None, missing) if missing else _compact_agent(cfg, rescue, stack, chosen_engine)
        if opened is not None:
            s12_engine.selection(chosen_engine, rescue, s12_engine.AGENT_PATH)
            return opened
        call, max_frames, path = _prior(cfg, rescue, stack, chosen_engine, runner_tried=not missing)
        s12_engine.selection(chosen_engine, rescue, path, reason)
        return call, max_frames
    if chosen_engine == "strands":
        # Explicit opt-in: no compact runner, MotionModel or brief shortcut, and no fallback to them.
        deadline = cfg["rescue_deadline"] if rescue else ollama_local.settings(detailed=True)["deadline"]
        model = s11_strands.open_provider(cfg, rescue=rescue, deadline=deadline, stack=stack)
        return _shared_budget(model, deadline), cfg["max_frames"]
    call, max_frames, _ = _prior(cfg, rescue, stack)
    return call, max_frames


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
