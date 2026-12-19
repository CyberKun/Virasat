"""Local Ollama adapter (Strands OllamaModel) restricted to loopback.

Rules enforced here:
* The host must be a literal loopback address over plain HTTP; "localhost"
  is pinned to 127.0.0.1. Proxies from the environment and redirects are
  disabled, so a request cannot leave the machine through them.
* Model names that point at Ollama Cloud ("...-cloud" tags) or at another
  registry host are refused, because a local Ollama server forwards those
  to a remote service.
* The model must already be installed. The adapter only asks the local server
  about it (``show``); it never calls ``pull``. Ollama's chat endpoint does
  not download missing models.
"""
from __future__ import annotations

import ipaddress
import os
import re
from urllib.parse import urlsplit

DEFAULT_HOST = "http://127.0.0.1:11434"
DEFAULT_MODEL = "qwen3-vl:2b"
VISION_ROLES = ("observe", "assess")
MAX_TOKENS = {"observe": 2000, "compose": 2000, "verify": 1000, "assess": 500,
              "rescue": 120}  # eight short labelled lines
RESCUE_CTX = 4096  # one 448 px photo plus a short prompt

_NAME = re.compile(r"^[a-z0-9][a-z0-9._-]*(?:/[a-z0-9][a-z0-9._-]*)?(?::[a-z0-9][a-z0-9._-]*)?$")


def loopback_host(value: str | None) -> str:
    """Return a normalised http://<loopback>:<port> URL or raise ValueError."""
    raw = (value or DEFAULT_HOST).strip()
    if "://" not in raw:
        raw = "http://" + raw
    parts = urlsplit(raw)
    if parts.scheme != "http":
        raise ValueError("Ollama host must use http on loopback")
    if parts.username or parts.password or parts.query or parts.fragment or parts.path not in ("", "/"):
        raise ValueError("Ollama host must be a bare loopback address")
    host = parts.hostname or ""
    if host == "localhost":
        host = "127.0.0.1"
    try:
        address = ipaddress.ip_address(host)
    except ValueError as exc:
        raise ValueError("Ollama host must be a loopback IP address") from exc
    if not address.is_loopback:
        raise ValueError("Ollama host must be a loopback IP address")
    try:
        port = parts.port or 11434
    except ValueError as exc:
        raise ValueError("Invalid Ollama port") from exc
    shown = f"[{address}]" if address.version == 6 else str(address)
    return f"http://{shown}:{port}"


def local_model_name(value: str | None) -> str:
    name = (value or DEFAULT_MODEL).strip()
    if not _NAME.match(name):
        raise ValueError("Invalid Ollama model name")
    if "cloud" in name:
        raise ValueError("Ollama Cloud models are not allowed; use a locally installed model")
    if "/" in name and "." in name.split("/", 1)[0]:
        raise ValueError("Models from other registries are not allowed")
    return name


def _int_env(name: str, default: int, low: int, high: int) -> int:
    value = os.environ.get(name)
    if value is None or not value.strip():
        return default
    if not value.strip().isdecimal() or not low <= int(value) <= high:
        raise ValueError(f"{name} must be an integer between {low} and {high}")
    return int(value)


def settings() -> dict:
    # qwen3-vl:2b supports thinking; it is off by default so tokens go to the answer.
    think = os.environ.get("VIRASAT_OLLAMA_THINK", "0").strip() or "0"
    if think not in ("0", "1", "omit"):
        raise ValueError("VIRASAT_OLLAMA_THINK must be 0, 1 or omit")
    mode = os.environ.get("VIRASAT_OLLAMA_MODE", "native").strip() or "native"
    if mode not in ("native", "agent"):
        raise ValueError("VIRASAT_OLLAMA_MODE must be native or agent")
    return {
        "host": loopback_host(os.environ.get("VIRASAT_OLLAMA_HOST")),
        "model_id": local_model_name(os.environ.get("VIRASAT_OLLAMA_MODEL")),
        "mode": mode,
        "num_ctx": _int_env("VIRASAT_OLLAMA_NUM_CTX", 16384, 2048, 262144),
        "timeout": _int_env("VIRASAT_OLLAMA_TIMEOUT", 300, 5, 3600),
        "max_frames": _int_env("VIRASAT_OLLAMA_MAX_FRAMES", 6, 0, 24),
        "think": None if think == "omit" else think == "1",
        # Full recipe calls share this budget. Media extraction is separate.
        "deadline": _int_env("VIRASAT_OLLAMA_DEADLINE", 120, 10, 3600),
        "rescue_deadline": _int_env("VIRASAT_RESCUE_DEADLINE", 120, 10, 900),
    }


def _client_args(cfg: dict) -> dict:
    # trust_env=False ignores HTTP(S)_PROXY and netrc; no redirects off loopback.
    return {"trust_env": False, "follow_redirects": False, "timeout": cfg["timeout"]}


def preflight(cfg: dict, roles=VISION_ROLES, client=None) -> None:
    """Check the local server has the model installed. Never downloads it."""
    import httpx
    host = loopback_host(cfg["host"])
    model = local_model_name(cfg["model_id"])
    if client is None:
        # ollama 0.6.5 ShowResponse discards remote_host and remote_model.
        # Inspect the actual JSON before sending any media to the model.
        try:
            with httpx.Client(**_client_args(cfg)) as local:
                response = local.post(host + "/api/show", json={"model": model})
                if response.status_code == 404:
                    raise RuntimeError(f"Local model {model} is not installed")
                response.raise_for_status()
                raw = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise RuntimeError("Local Ollama server is not reachable or returned invalid metadata") from exc
        if not isinstance(raw, dict) or raw.get("remote_host") or raw.get("remote_model"):
            raise RuntimeError("Cannot verify a local model; refusing inference")
        capabilities = raw.get("capabilities")
        if roles and (not isinstance(capabilities, list) or "vision" not in capabilities):
            raise RuntimeError("Local model must advertise vision capability")
        return

    import ollama
    try:
        info = client.show(cfg["model_id"])
    except ollama.ResponseError as exc:
        if getattr(exc, "status_code", None) == 404:
            raise RuntimeError(f"Local model {cfg['model_id']} is not installed. Install it yourself with "
                               f"`ollama pull {cfg['model_id']}`; Virasat never downloads models.") from exc
        raise RuntimeError(f"Local Ollama server error ({exc.status_code})") from exc
    except Exception as exc:  # connection refused, timeout
        raise RuntimeError(f"Local Ollama server is not reachable at {cfg['host']} "
                           f"({type(exc).__name__})") from exc
    extra = getattr(info, "model_extra", None) or {}
    if extra.get("remote_host") or extra.get("remote_model"):
        raise RuntimeError("The configured model is served remotely; only local models are allowed")
    capabilities = getattr(info, "capabilities", None)
    if capabilities is not None and roles and "vision" not in capabilities:
        raise RuntimeError(f"Local model {cfg['model_id']} does not accept images")


class LocalModels:
    """Model factory for StrandsProvider: one checked OllamaModel per role."""

    def __init__(self, cfg: dict, client=None):
        self.cfg = {**cfg, "host": loopback_host(cfg["host"]),
                    "model_id": local_model_name(cfg["model_id"])}
        self._client = client
        self._checked = False

    def __call__(self, role: str):
        if not self._checked:
            preflight(dict(self.cfg, timeout=min(10, self.cfg["timeout"])), client=self._client)
            self._checked = True
        from strands.models.ollama import OllamaModel

        extra = {} if self.cfg.get("think") is None else {"think": self.cfg["think"]}
        num_ctx = min(self.cfg["num_ctx"], RESCUE_CTX) if role == "rescue" else self.cfg["num_ctx"]
        return OllamaModel(
            self.cfg["host"],
            ollama_client_args=_client_args(self.cfg),
            model_id=self.cfg["model_id"],
            max_tokens=MAX_TOKENS[role],
            temperature=0.0,
            keep_alive="5m",
            options={"num_ctx": num_ctx, **({"num_thread": 4} if os.getenv("VIRASAT_BRIEF") == "1" else {})},
            additional_args=extra or None,
        )


def provider(cfg: dict | None = None, client=None, *, deadline: int | None = None):
    from .strands_provider import StrandsProvider

    cfg = cfg or settings()
    return StrandsProvider(LocalModels(cfg, client), mode=cfg["mode"], max_tokens=MAX_TOKENS,
                           brief=os.getenv("VIRASAT_BRIEF") == "1",
                           deadline=deadline if deadline is not None else cfg.get("deadline"))
