"""Opt-in local Strands SDK engine for Full recipe and Cooking Rescue (Sprint 11).

``VIRASAT_LOCAL_ENGINE`` selects how agents.local_pipeline serves a request:

* unset, empty or ``auto``: the existing behaviour. Windows installations
  that pass the compact checks use the request-scoped compact runner; other
  installations use the shared StrandsProvider from agents.ollama_local.
* ``strands``: every observe, compose, verify and rescue call goes through
  one Strands ``OllamaModel`` on the validated loopback host. The compact
  runner, MotionModel and the rule-based brief shortcuts are bypassed.
* ``strands-compact``: one tool-free Strands Agent turn per role with the
  verified local Windows runner, single-frame motion and constrained JSON.
  Fails closed when the SDK or runner is unavailable.
* ``prefer-strands`` (Sprint 12): the ``strands-compact`` route when its
  prerequisites are met before generation, otherwise the ``auto`` route with
  a logged reason. See agents.s12_engine.

Any other value is rejected. No value can select Bedrock or another paid
provider, and there is no fallback from ``strands`` to the default engine.

Within the strands engine, ``VIRASAT_OLLAMA_MODE`` keeps its existing meaning:
``native`` (default) calls ``OllamaModel.structured_output``, which sends the
JSON schema as Ollama's ``format`` field in one request; ``agent`` invokes a
tool-less ``strands.Agent`` with ``structured_output_model`` and no retries.
Rescue always uses ``OllamaModel.stream``.

Each call logs one line on the ``agents.s11_strands`` logger with the engine,
role, execution path, status and duration. Nothing else is logged. A path is
reported with status ``ok`` only after the SDK call returned.
"""
from __future__ import annotations

import logging
import os
import time

from . import ollama_local
from .strands_provider import MAX_STRUCTURED_ATTEMPTS, MAX_TURNS, StrandsProvider

log = logging.getLogger(__name__)

ENV = "VIRASAT_LOCAL_ENGINE"
ENGINES = ("auto", "strands", "strands-compact", "prefer-strands")
FULL_ROLES = ("observe", "compose", "verify")
RESCUE_ROLES = ("rescue",)

# Execution paths that can appear in the trace.
AGENT = "strands-agent"      # strands.Agent invoked with structured_output_model
NATIVE = "strands-native"    # OllamaModel.structured_output (schema as Ollama format)
STREAM = "strands-stream"    # OllamaModel.stream, plain text
COMPACT = "compact"          # request-scoped compact runner (default engine on Windows)
DEFAULT_STRANDS = "default-strands-provider"  # shared StrandsProvider via ollama_local.provider
COMPACT_AGENT = "strands-compact-agent"
PATHS = (AGENT, NATIVE, STREAM, COMPACT, DEFAULT_STRANDS, COMPACT_AGENT)


def engine_choice(value: str | None = None) -> str:
    """Only accept the explicitly supported local engines."""
    raw = os.environ.get(ENV) if value is None else value
    choice = (raw or "").strip().casefold() or "auto"
    if choice not in ENGINES:
        raise ValueError(f"{ENV} must be unset, auto, strands, strands-compact or prefer-strands")
    return choice


def _emit(engine: str, role: str, path: str, status: str, elapsed: float, **counts: int):
    record = {"engine": engine, "role": role, "path": path, "status": status, "elapsed": round(elapsed, 3),
              **counts}
    log.info("Local inference engine=%s role=%s path=%s status=%s elapsed=%.1fs%s",
             engine, role, path, status, elapsed, "".join(f" {k}={v}" for k, v in counts.items()),
             extra={"s11": record})


def _status(exc: BaseException) -> str:
    if isinstance(exc, ValueError):
        return "invalid"
    if isinstance(exc, TimeoutError) or isinstance(exc.__cause__, TimeoutError):
        return "timeout"
    if isinstance(exc, RuntimeError):
        return "timeout" if "time budget" in str(exc) else "unavailable"
    return "error"


def traced(call, path: str, engine: str = "auto"):
    """Log role, path, status and duration around an existing provider callable."""
    def wrapper(role, system, content):
        started = time.monotonic()
        try:
            result = call(role, system, content)
        except BaseException as exc:
            _emit(engine, role, path, _status(exc), time.monotonic() - started)
            raise
        _emit(engine, role, path, "ok", time.monotonic() - started)
        return result
    return wrapper


class OllamaFactory:
    """One Strands OllamaModel per request, reused for every role of that request."""

    def __init__(self, cfg: dict, *, rescue: bool, client=None):
        self.cfg = {**cfg, "host": ollama_local.loopback_host(cfg["host"]),
                    "model_id": ollama_local.local_model_name(cfg["model_id"])}
        self.roles = RESCUE_ROLES if rescue else FULL_ROLES
        self.rescue = rescue
        self._client = client  # optional ollama client for preflight, as in LocalModels
        self.model = None
        self.created = 0

    def __call__(self, role: str):
        if role not in self.roles:
            raise ValueError(f"The strands engine does not serve the {role} role here")
        from strands.models.ollama import OllamaModel

        tokens = ollama_local.MAX_TOKENS[role]
        if self.model is None:
            # Same metadata check as the default path: installed, local, vision capable.
            ollama_local.preflight(dict(self.cfg, timeout=min(10, self.cfg["timeout"])), client=self._client)
            extra = {} if self.cfg.get("think") is None else {"think": self.cfg["think"]}
            num_ctx = min(self.cfg["num_ctx"], ollama_local.RESCUE_CTX) if self.rescue else self.cfg["num_ctx"]
            self.model = OllamaModel(
                self.cfg["host"],
                ollama_client_args=ollama_local._client_args(self.cfg),
                model_id=self.cfg["model_id"],
                max_tokens=tokens,
                temperature=0.0,
                keep_alive="5m",
                options={"num_ctx": num_ctx},
                additional_args=extra or None,
            )
            self.created += 1
        else:
            self.model.update_config(max_tokens=tokens)
        if not isinstance(self.model, OllamaModel):  # pragma: no cover - defensive
            raise RuntimeError("The strands engine only runs the local OllamaModel")
        return self.model

    def close(self):
        self.model = None


class TracedStrandsProvider(StrandsProvider):
    """StrandsProvider that records which SDK interface actually returned.

    The shared provider is not modified. This subclass disables the
    rule-based brief shortcut, records the path after each SDK call returns,
    and uses an Agent without model retries in agent mode.
    """

    def __init__(self, factory: OllamaFactory, *, mode: str, deadline: float | None):
        super().__init__(factory, mode=mode, max_tokens=ollama_local.MAX_TOKENS, brief=False, deadline=deadline)
        self.trace: list[dict] = []
        self._observed = None

    def __call__(self, role, system, content):
        self._observed = None
        started = time.monotonic()
        intended = STREAM if role == "rescue" else (AGENT if self.mode == "agent" else NATIVE)
        try:
            result = super().__call__(role, system, content)
        except BaseException as exc:
            self._record(role, self._observed or intended, _status(exc), started)
            raise
        if self._observed is None:  # pragma: no cover - every successful branch sets it
            self._record(role, intended, "unobserved", started)
            raise RuntimeError(f"{role}: no Strands call was observed")
        self._record(role, self._observed, "ok", started)
        return result

    def _record(self, role, path, status, started):
        elapsed = time.monotonic() - started
        self.trace.append({"role": role, "path": path, "status": status, "elapsed": round(elapsed, 3)})
        _emit("strands", role, path, status, elapsed)

    def _native(self, model, schema, system, content):
        output = super()._native(model, schema, system, content)
        if output is not None:
            self._observed = NATIVE
        return output

    def _text(self, model, system, content, max_tokens):
        from .rescue import parse_answer
        result = super()._text(model, system, content, max_tokens)
        self._observed = STREAM
        fields = parse_answer(result["text"], truncated=result["truncated"])
        if fields["_missing"] or fields["_conflicts"]:
            raise ValueError("Incomplete or conflicting Strands photo output")
        return result

    def _agent(self, model, schema, system, content, role):
        from strands import Agent, ModelRetryStrategy
        from strands.models.ollama import OllamaModel
        from strands.types.agent import Limits

        if not isinstance(model, OllamaModel):
            raise RuntimeError("The strands engine only runs the local OllamaModel")
        agent = Agent(
            model=model,            # explicit local model; never the SDK default
            tools=[],
            system_prompt=system,
            callback_handler=None,
            retry_strategy=ModelRetryStrategy(max_attempts=1),  # no network retries
            name=f"virasat-{role}",
        )
        limits = Limits(turns=MAX_TURNS, structured_output_attempts=MAX_STRUCTURED_ATTEMPTS)
        limits["output_tokens"] = ollama_local.MAX_TOKENS[role] * MAX_TURNS
        result = agent(content, structured_output_model=schema, limits=limits)
        if result.structured_output is None:
            raise ValueError(f"no structured output (stop reason {result.stop_reason})")
        self._observed = AGENT
        return result.structured_output


def require_sdk():
    """Fail before any request when the SDK or its Ollama adapter is missing."""
    try:
        import pydantic  # noqa: F401
        import strands  # noqa: F401
        from strands.models.ollama import OllamaModel  # noqa: F401
        import ollama  # noqa: F401
    except ImportError as exc:
        raise RuntimeError("VIRASAT_LOCAL_ENGINE=strands needs the installed strands-agents SDK with its "
                           "Ollama extra. No other engine was used.") from exc


def open_provider(cfg: dict, *, rescue: bool, deadline: float, stack=None, client=None) -> TracedStrandsProvider:
    """Build the request-scoped strands provider. Settings were validated by the caller."""
    require_sdk()
    factory = OllamaFactory(cfg, rescue=rescue, client=client)
    if stack is not None:
        stack.callback(factory.close)
    return TracedStrandsProvider(factory, mode=cfg["mode"], deadline=deadline)
